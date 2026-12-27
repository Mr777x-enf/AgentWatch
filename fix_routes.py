"""Offline remediation: preview, approval, job status and local-only draft."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    PlainTextResponse,
)
from pydantic import BaseModel, ConfigDict, Field

import fix_storage as store
from evaluation_routes import admin
from fix_fixture import draft, verified


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    trace: UUID
    revision: int = Field(strict=True, ge=1, le=2**63 - 1)
    occurrences: int = Field(strict=True, ge=1, le=2**63 - 1)
    generator: Literal["offline/index-manifest-v1"]
    repository: Literal["sample"]
    commit: Literal["v2"]
    cap_micros: int = Field(strict=True, ge=0, le=0)
    approved: bool = Field(strict=True)
    allow_fixture: bool = Field(strict=True)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["draft", "decline", "cancel"]


async def missing(request, exc):
    return JSONResponse({"detail": "fixture or job not available"}, 404)


async def denied(request, exc):
    return JSONResponse(
        {"detail": "stale evidence, missing approval or invalid transition"}, 409
    )


def register(app, viewer, templates):
    router = APIRouter(tags=["Offline fixes"])
    app.add_exception_handler(store.Missing, missing)
    app.add_exception_handler(store.Denied, denied)

    @router.get("/v1/incidents/{incident}/fix-plan")
    def plan(incident: UUID, project=Depends(viewer)):
        return store.plan(project, incident)

    @router.post("/v1/incidents/{incident}/fixes", status_code=202)
    def submit(incident: UUID, data: Approval, project=Depends(admin)):
        if not data.approved or not data.allow_fixture:
            raise HTTPException(403, "explicit approval required")
        job = store.approve(project, incident, data)
        return {"job_id": job, "status_url": f"/v1/fixes/{job}"}

    @router.get("/v1/fixes/{job}")
    def status(job: UUID, project=Depends(viewer)):
        return store.get_job(project, job)

    @router.post("/v1/fixes/{job}/decision")
    def decide(job: UUID, data: Decision, project=Depends(admin)):
        store.decide(project, job, data.action)
        return data

    @router.get("/v1/fixes/{job}/draft")
    def download(job: UUID, project=Depends(viewer)):
        task = store.get_job(project, job)
        if (
            task["status"] != "completed"
            or task["decision"] != "draft"
            or not task["current"]
            or not verified(task["report"])
        ):
            raise store.Denied
        return PlainTextResponse(
            draft(task["report"]),
            headers={"Content-Disposition": 'attachment; filename="fixture-pr.md"'},
        )

    @router.get("/fixes.js", include_in_schema=False)
    def script():
        return FileResponse("templates/fixes.js", media_type="text/javascript")

    @router.get("/fixes", response_class=HTMLResponse)
    def page(
        request: Request,
        incident: UUID,
        job: UUID | None = None,
        project=Depends(viewer),
    ):
        plan_data = store.plan(project, incident)
        task = (
            store.get_job(project, job or plan_data["latest"])
            if job or plan_data["latest"]
            else None
        )
        if task and task["incident"] != incident:
            raise store.Missing
        return templates.TemplateResponse(
            request=request,
            name="fixes.html",
            context={"plan": plan_data, "job": task, "active": store.ACTIVE},
        )

    app.include_router(router)
