"""Project-admin management of named viewer and developer accounts."""

from typing import Literal
from uuid import UUID

import psycopg
from fastapi import Depends, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.security import HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

import audit_storage
import member_storage as members


def team_admin(auth=Depends(HTTPBearer())) -> tuple[UUID, UUID | None]:
    identity = members.team_identity(auth.credentials)
    if not identity:
        raise HTTPException(401)
    return identity


class Member(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=r"^[a-z][a-z0-9_.-]{2,47}$")
    role: Literal["viewer", "developer", "team_admin"]


def register(app, viewer, templates):
    @app.get("/team")
    def team(request: Request, project=Depends(viewer)):
        return templates.TemplateResponse(request, "team.html", {})

    @app.get("/team.js", include_in_schema=False)
    def script():
        return FileResponse("templates/team.js", media_type="text/javascript")

    @app.get("/v1/audit")
    def audit(identity=Depends(team_admin)):
        return audit_storage.recent(identity[0])

    @app.get("/v1/members")
    def listing(identity=Depends(team_admin)):
        return members.members(identity[0])

    @app.post("/v1/members", status_code=201)
    def create(data: Member, identity=Depends(team_admin)):
        if data.username == "demo":
            raise HTTPException(409, "username unavailable")
        try:
            return members.create(identity[0], data.username, data.role, identity[1])
        except PermissionError:
            raise HTTPException(403, "project administrator required") from None
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409, "username unavailable") from None

    @app.delete("/v1/members/{member}", status_code=204)
    def revoke(member: UUID, identity=Depends(team_admin)):
        try:
            removed = members.revoke(identity[0], member, identity[1])
        except PermissionError:
            raise HTTPException(403) from None
        if not removed:
            raise HTTPException(404)
