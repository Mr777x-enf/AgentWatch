"""HTTP boundary for the local vertical slice."""

from datetime import UTC
from typing import Annotated, Literal
from uuid import UUID

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.security import HTTPBasic, HTTPBearer
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict, Field, model_validator

import billing_routes
import demo
import evaluation_routes
import fix_routes
import incident_routes
import member_routes
import member_storage
import storage
from agentwatch.metrics import BOUNDS_US
from agentwatch.policy import Policy
from monitoring import fingerprint, preview
from rules import diagnose

app = FastAPI(title="AgentWatch")
templates = Jinja2Templates(directory="templates")
Count = Annotated[int, Field(strict=True, ge=0, le=10**9)]
Time = Annotated[int, Field(strict=True, ge=0, le=10**15)]


class Span(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: Literal["vector_search", "generation", "tool", "other"]
    elapsed_us: Time
    result_count: Count | None = None
    cost_micros: Count | None = None
    latency_ms: Count | None = None
    error: bool = False
    invalid: bool = False
    ignored: bool = False
    missing_file: bool = False
    no_progress: bool = False
    requested: Literal["v1", "v2"] | None = None
    indexed: Literal["v1", "v2"] | None = None


class Envelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    environment: Literal["unknown", "production", "staging", "development", "test"] = (
        "unknown"
    )
    release: str = Field(
        "unknown",
        pattern=r"^(unknown|v(0|[1-9][0-9]{0,3})(\.(0|[1-9][0-9]{0,3})){0,3})$",
    )
    operation: Literal["login", "search", "agent", "request"]
    failed: bool = Field(strict=True)
    duration_us: Time
    truncated: bool = Field(False, strict=True)
    reasons: list[Literal["random", "selected_tool", "critical_tag", "failure"]] = (
        Field(default_factory=list, max_length=4)
    )
    spans: list[Span] = Field(max_length=64)


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.method == "POST":
        size = request.headers.get("content-length", "")
        if (
            not size.isdecimal()
            or len(size) > 6
            or int(size) > 65536
            or "transfer-encoding" in request.headers
        ):
            return JSONResponse({"detail": "bounded body required"}, 413)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path in (
        "/",
        "/dashboard",
        "/team",
        "/evaluations",
        "/incidents",
        "/fixes",
        "/billing",
    ):
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; connect-src 'self'; form-action 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"
        )
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail": "invalid telemetry or selector"}, 422)


@app.exception_handler(psycopg.Error)
async def unavailable(request, exc):
    return JSONResponse({"detail": "storage unavailable"}, 503)


def viewer(request: Request, credentials=Depends(HTTPBasic())):
    peer = request.client.host if request.client else "unknown"
    window = member_storage.reserve_login(peer)
    if window is None:
        raise HTTPException(
            429, "Too many login attempts", headers={"Retry-After": "60"}
        )
    project = member_storage.authenticate(credentials.username, credentials.password)
    if not project:
        raise HTTPException(401, headers={"WWW-Authenticate": "Basic"})
    member_storage.refund_login(peer, window)
    return project


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    storage.check_readiness()
    return health()


@app.post("/v1/ingest/traces")
def ingest(request: Request, event: Envelope, auth=Depends(HTTPBearer())):
    project = storage.identify(auth.credentials)
    if not project:
        raise HTTPException(401)
    data = event.model_dump(mode="json", exclude_defaults=True)
    status = storage.save(
        project, data, diagnose(data["spans"]), int(request.headers["content-length"])
    )
    if status == "conflict":
        raise HTTPException(409, "trace id reused")
    return {"id": event.id, "status": status}


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, project=Depends(viewer)):
    stats = storage.overview(project)
    rows = storage.recent_traces(project)
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"stats": stats, "rows": rows, "bounds": BOUNDS_US, "utc": UTC},
    )


@app.get("/dashboard.js", include_in_schema=False)
def dashboard_script():
    return FileResponse("templates/dashboard.js", media_type="text/javascript")


@app.get("/", response_class=HTMLResponse)
def explorer(
    request: Request,
    trace: UUID | None = None,
    compare: bool = False,
    project=Depends(viewer),
):
    overview = storage.overview(project)
    rows, selected, spans, counts = storage.explore(project, trace)
    if trace and not selected:
        raise HTTPException(404)
    fixture = (
        selected
        and selected["id"] == getattr(app.state, "login_id", None)
        and project == getattr(app.state, "demo_project", None)
    )
    findings = diagnose(spans)
    if selected and selected["failed"] and not findings:
        findings["Application failure"] = "The application reported a failed request."
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "rows": rows,
            "stats": overview,
            "bounds": BOUNDS_US,
            "history": storage.history(project),
            "t": selected,
            "spans": spans,
            "counts": counts,
            "findings": findings,
            "fingerprint": fingerprint,
            "fixture": fixture,
            "question": demo.QUESTION,
            "answer": demo.ANSWER,
            "report": demo.comparison() if fixture and compare else None,
        },
    )


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    requests: Count
    failures: Count
    buckets: list[Count] = Field(min_length=10, max_length=10)

    @model_validator(mode="after")
    def consistent(self):
        if (
            not self.requests
            or self.failures > self.requests
            or sum(self.buckets) != self.requests
        ):
            raise ValueError("inconsistent counters")
        return self


def writer(auth=Depends(HTTPBearer())):
    project = storage.identify(auth.credentials)
    if not project:
        raise HTTPException(401)
    return project


@app.post("/v1/ingest/metrics")
def metrics(batch: Batch, project=Depends(writer)):
    status = storage.record_metrics(project, batch)
    if status == "conflict":
        raise HTTPException(409)
    return {"id": batch.id, "status": status}


@app.get("/v1/sdk/config")
def configuration(project=Depends(writer)):
    stats = storage.overview(project)
    return {key: stats[key] for key in ("version", "sampling", "rate_cap")}


@app.get("/metrics")
def operational(project=Depends(viewer)):
    return {**storage.overview(project), "upper_bounds_us": [*BOUNDS_US, None]}


class Revision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected: Count
    sampling: dict
    thresholds: list[Annotated[int, Field(strict=True, ge=1, le=100)]] | None = Field(
        None, min_length=1, max_length=10
    )

    @model_validator(mode="after")
    def validate_revision(self):
        if (
            self.thresholds is not None
            and sorted(set(self.thresholds)) != self.thresholds
        ):
            raise ValueError("thresholds must be strictly increasing")
        try:
            Policy(**self.sampling)
        except TypeError:
            raise ValueError("invalid sampling fields") from None
        return self


@app.post("/v1/config/preview")
def preview_policy(change: Revision, project=Depends(viewer)):
    stats = storage.overview(project)
    if stats["version"] != change.expected:
        raise HTTPException(409, "reload current policy")
    return preview(stats, Policy(**change.sampling))


@app.post("/v1/admin/config")
def update_policy(change: Revision, auth=Depends(HTTPBearer())):
    version = storage.configure(
        auth.credentials, change.sampling, change.expected, change.thresholds
    )
    if version is None:
        raise HTTPException(401)
    if version < 0:
        raise HTTPException(409, "reload current policy")
    return {"version": version}


@app.get("/settings.js", include_in_schema=False)
def settings_script():
    return FileResponse("templates/settings.js", media_type="text/javascript")


evaluation_routes.register(app, viewer, templates)
incident_routes.register(app, viewer, templates)


fix_routes.register(app, viewer, templates)
billing_routes.register(app, viewer, templates)
member_routes.register(app, viewer, templates)
