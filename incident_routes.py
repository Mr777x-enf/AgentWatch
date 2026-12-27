"""Project-scoped incident reads and delegated triage."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.security import HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

import audit_storage
import incident_storage as repo
import storage
from incidents import Status
from member_storage import triage_identity


class Triage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    status: Status
    owner: str | None = Field(pattern=r"^[a-zA-Z0-9_.-]{1,48}$")
    expected: int = Field(ge=1, le=2**63 - 1)


def load(project, incident=None, key=None, default=False):
    with storage.connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        rows = repo.listing(db, project)
        selected = None
        if incident is not None or key is not None:
            selected = next(
                (
                    r
                    for r in rows
                    if (r["id"] == incident and key is None)
                    or (r["fingerprint"] == key and incident is None)
                ),
                None,
            )
            if not selected:
                raise HTTPException(404)
        elif rows and default:
            selected = rows[0]
        return rows, repo.investigate(db, project, selected) if selected else None


def register(app, viewer, templates):
    router = APIRouter(tags=["Incidents"])

    @router.get("/v1/incidents")
    def index(project=Depends(viewer)):
        return load(project)[0]

    @router.get("/v1/incidents/{incident}")
    def detail(incident: UUID, project=Depends(viewer)):
        return load(project, incident)[1]

    @router.post("/v1/incidents/{incident}/triage")
    def update(incident: UUID, data: Triage, auth=Depends(HTTPBearer())):
        with storage.connect() as db:
            identity = triage_identity(db, auth.credentials)
            if not identity:
                raise HTTPException(401)
            project, actor = identity
            row = repo.triage(
                db, project, incident, data.status, data.owner, data.expected
            )
            if not row:
                if not any(r["id"] == incident for r in repo.listing(db, project)):
                    raise HTTPException(404)
                raise HTTPException(409, "refresh the incident")
            audit_storage.record(
                db,
                project,
                "incident.triaged",
                incident,
                actor=actor,
                revision=row["revision"],
            )
            return row

    @router.get("/incidents.js", include_in_schema=False)
    def script():
        return FileResponse("templates/incidents.js", media_type="text/javascript")

    @router.get("/incidents", response_class=HTMLResponse)
    def dashboard(
        request: Request,
        incident: UUID | None = None,
        key: str | None = None,
        project=Depends(viewer),
    ):
        from typing import get_args

        rows, selected = load(project, incident, key, True)
        return templates.TemplateResponse(
            request=request,
            name="incidents.html",
            context={"rows": rows, "item": selected, "statuses": get_args(Status)},
        )

    app.include_router(router)
