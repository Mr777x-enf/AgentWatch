"""Evaluation console and API, with separate viewer and administrator scopes."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.security import HTTPBearer

import billing_storage as ledger
import evaluation_storage as store
import live_provider
import live_storage
import trial_storage as trials
from evaluation import Dataset, Review, Run, compare
from judging import ProviderUnavailable, Sample, configured_judge
from live_provider import Consent


def admin(auth=Depends(HTTPBearer())):
    project = store.admin_project(auth.credentials)
    if not project:
        raise HTTPException(401)
    return project


async def missing(request, exc):
    return JSONResponse({"detail": "not found"}, 404)


async def conflict(request, exc):
    return JSONResponse({"detail": "conflicting revision, name or request id"}, 409)


def register(app, viewer, templates):
    router = APIRouter(tags=["Evaluations"])
    app.add_exception_handler(store.Missing, missing)
    app.add_exception_handler(store.Conflict, conflict)

    @router.get("/v1/datasets")
    def datasets(project=Depends(viewer)):
        return store.catalog(project)

    @router.post("/v1/datasets", status_code=201)
    def create(data: Dataset, project=Depends(admin)):
        return store.publish(project, data)

    @router.post("/v1/datasets/{dataset}/versions", status_code=201)
    def revise(dataset: UUID, expected: int, data: Dataset, project=Depends(admin)):
        return store.publish(project, data, dataset, expected)

    @router.get("/v1/datasets/{dataset}/versions/{version}")
    def export(dataset: UUID, version: int, project=Depends(viewer)):
        return JSONResponse(
            store.version_data(project, dataset, version),
            headers={"Content-Disposition": 'attachment; filename="dataset.json"'},
        )

    @router.post("/v1/datasets/{dataset}/versions/{version}/runs")
    def execute(dataset: UUID, version: int, run: Run, project=Depends(admin)):
        try:
            return store.execute(project, dataset, version, run)
        except ValueError:
            raise HTTPException(
                422, "check case IDs, repositories and commits"
            ) from None

    @router.get("/v1/evaluations/{run}")
    def result(run: UUID, project=Depends(viewer)):
        return store.details(project, run)

    @router.post("/v1/evaluations/{run}/reviews")
    def human_review(run: UUID, data: Review, project=Depends(admin)):
        store.review(project, run, data)
        return data

    @router.post("/v1/live/receipts")
    def receipts(
        request: Request, data: live_storage.ReceiptSearch, project=Depends(admin)
    ):
        if request.headers.get("X-Preview-Project", str(project)) != str(project):
            raise store.Missing
        return live_storage.search(project, data)

    @router.get("/v1/evaluations/{run}/live/{case_id}")
    def live_receipt(request: Request, run: UUID, case_id: str, project=Depends(admin)):
        if request.headers.get("X-Preview-Project", str(project)) != str(project):
            raise store.Missing
        return live_storage.receipt(project, run, case_id)

    @router.post("/v1/evaluations/{run}/live/{case_id}/reconcile")
    def reconcile(
        request: Request,
        run: UUID,
        case_id: str,
        data: live_storage.Reconciliation,
        project=Depends(admin),
    ):
        if request.headers.get("X-Preview-Project", str(project)) != str(project):
            raise store.Missing
        try:
            return live_storage.reconcile(
                project, run, case_id, data, request.headers.get("X-Team-Key")
            )
        except PermissionError:
            raise HTTPException(403, "check verification and team credential") from None

    @router.post("/v1/evaluations/{run}/live")
    def live(request: Request, run: UUID, data: Consent, project=Depends(admin)):
        if request.headers.get("X-Preview-Project", str(project)) != str(project):
            raise store.Missing
        try:
            return live_storage.execute(
                project, run, data, request.headers.get("X-Team-Key")
            )
        except live_storage.BudgetExceeded:
            raise HTTPException(429, "monthly live budget exceeded") from None
        except PermissionError:
            raise HTTPException(
                403, "check approvals, model, charge ceiling and team credential"
            ) from None
        except ProviderUnavailable:
            raise HTTPException(503, "live checks disabled") from None

    @router.post("/v1/evaluations/{run}/trial")
    def trial(run: UUID, data: trials.Approval, project=Depends(admin)):
        try:
            return trials.trial(project, run, data)
        except PermissionError:
            raise HTTPException(403, "explicit approval required") from None
        except ledger.Conflict:
            raise HTTPException(
                409, "check answered cases, cap and sandbox credits"
            ) from None

    @router.post("/v1/evaluations/{run}/samples")
    def sample(run: UUID, data: Sample, project=Depends(admin)):
        try:
            return store.sample_run(project, run, data)
        except ProviderUnavailable:
            raise HTTPException(503, "offline judge unavailable") from None
        except store.Exhausted:
            raise HTTPException(429, "evaluation pool exhausted") from None

    @router.get("/evaluations.js", include_in_schema=False)
    def script():
        return FileResponse("templates/evaluations.js", media_type="text/javascript")

    @router.get("/evaluations", response_class=HTMLResponse)
    def dashboard(
        request: Request,
        dataset: UUID | None = None,
        version: int | None = None,
        run: UUID | None = None,
        baseline: UUID | None = None,
        project=Depends(viewer),
    ):
        catalog = store.catalog(project)
        selected = (
            next((d for d in catalog if d["id"] == dataset), None)
            if dataset
            else next(iter(catalog), None)
        )
        if not selected and (dataset or version is not None or run or baseline):
            raise store.Missing
        data = None
        runs = []
        active = prior = delta = None
        observed = {}
        if selected:
            dataset = selected["id"]
            if version is None:
                version = selected["version"]
            data = store.version_data(project, dataset, version)
            runs = store.history(project, dataset, version)
            if run or runs:
                active = store.details(project, run or runs[0]["id"])
                if (active["dataset"], active["version"]) != (dataset, version):
                    raise store.Missing
                observed = {o["case_id"]: o for o in active["observations"]}
            if baseline:
                prior = store.details(project, baseline)
                if not active or (prior["dataset"], prior["version"]) != (
                    dataset,
                    version,
                ):
                    raise store.Missing
                if prior["evaluator"] != active["evaluator"]:
                    raise store.Conflict
                delta = compare(prior["report"], active["report"])
        try:
            judge_version = configured_judge().version
        except ProviderUnavailable:
            judge_version = None
        return templates.TemplateResponse(
            request=request,
            name="evaluations.html",
            context={
                "catalog": catalog,
                "judge_version": judge_version,
                "trial": trials.status(project, active["id"]) if active else None,
                "quote": trials.UNIT_MICROS
                * sum(bool(o.get("answer")) for o in observed.values()),
                "pools": store.budgets(project),
                "selected": selected,
                "version": version,
                "data": data,
                "runs": runs,
                "active": active,
                "prior": prior,
                "delta": delta,
                "observed": observed,
                "live_project": str(project),
                "live_enabled": live_provider.enabled(project),
                "live_model": live_provider.MODEL,
                "actor_required": live_storage.actor_required(),
                "live_budget": live_storage.overview(project) if active else None,
                "live_quote": live_provider.QUOTE,
                "evidence": live_provider.evidence,
            },
        )

    app.include_router(router)
