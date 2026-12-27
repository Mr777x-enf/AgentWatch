"""Project-admin management of named viewer and developer accounts."""

from typing import Literal
from uuid import UUID

import psycopg
from fastapi import Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

import audit_storage
import member_storage as members
from evaluation_routes import admin


class Member(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=r"^[a-z][a-z0-9_.-]{2,47}$")
    role: Literal["viewer", "developer"]


def register(app, viewer, templates):
    @app.get("/team")
    def team(request: Request, project=Depends(viewer)):
        return templates.TemplateResponse(request, "team.html", {})

    @app.get("/team.js", include_in_schema=False)
    def script():
        return FileResponse("templates/team.js", media_type="text/javascript")

    @app.get("/v1/audit")
    def audit(project=Depends(admin)):
        return audit_storage.recent(project)

    @app.get("/v1/members")
    def listing(project=Depends(admin)):
        return members.members(project)

    @app.post("/v1/members", status_code=201)
    def create(data: Member, project=Depends(admin)):
        if data.username == "demo":
            raise HTTPException(409, "username unavailable")
        try:
            return members.create(project, data.username, data.role)
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, "username unavailable") from None

    @app.delete("/v1/members/{member}", status_code=204)
    def revoke(member: UUID, project=Depends(admin)):
        if not members.revoke(project, member):
            raise HTTPException(404)
