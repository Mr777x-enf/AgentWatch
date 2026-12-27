"""No payment or model provider is called by these sandbox endpoints."""

from typing import Literal
from uuid import UUID

from fastapi import Depends, HTTPException, Request, Response
from fastapi.security import HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

import billing_storage as ledger


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    action: Literal["invoice", "hold", "completed", "cancelled", "failed"]
    amount_micros: int = Field(strict=True, ge=0, le=20000000)
    approved: bool = Field(strict=True)


class Member(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["viewer", "developer", "admin"]


def principal(auth=Depends(HTTPBearer())) -> tuple[UUID, str]:
    result = ledger.identity(auth.credentials)
    if not result:
        raise HTTPException(401)
    return result


def register(app, viewer, templates):
    @app.get("/billing")
    def dashboard(request: Request, project=Depends(viewer)):
        return templates.TemplateResponse(
            request, "billing.html", {"account": ledger.summary(project)}
        )

    @app.get("/v1/billing")
    def account(user=Depends(principal)):
        return ledger.summary(user[0])

    @app.post("/v1/billing/members")
    def issue(data: Member, response: Response, user=Depends(principal)):
        if user[1] != "owner":
            raise HTTPException(403)
        response.headers["Cache-Control"] = "no-store"
        return ledger.invite(user[0], data.role)

    @app.delete("/v1/billing/members/{member}", status_code=204)
    def remove(member: UUID, user=Depends(principal)):
        if user[1] != "owner":
            raise HTTPException(403)
        if not ledger.revoke(user[0], member):
            raise HTTPException(404)

    @app.post("/v1/billing/events")
    def event(data: Action, user=Depends(principal)):
        kind = data.action if data.action in ("invoice", "hold") else "close"
        if (
            not data.approved
            or user[1] == "viewer"
            or (user[1] == "developer" and kind != "hold")
        ):
            raise HTTPException(403)
        try:
            return ledger.post(user[0], data.id, kind, data.amount_micros, data.action)
        except ledger.Conflict:
            raise HTTPException(409, "invalid or conflicting sandbox event") from None
