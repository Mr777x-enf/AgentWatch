"""Exercise the approval boundary, real child process and PostgreSQL leases."""

import secrets
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import demo
import fix_storage as jobs
import storage
from api import app
from fix_fixture import GENERATOR, draft, generate, verified
from fix_worker import process_one
from local import cluster


@pytest.mark.parametrize("fault", ["missing", "leak", "regression", "cost", "path"])
def test_fail_closed(fault):
    report = generate()
    if fault == "missing":
        report["rows"].pop()
    if fault == "leak":
        report["rows"][3]["after"] = ["restricted"]
    if fault == "regression":
        report["rows"][1]["after"] = []
    if fault == "cost":
        report["cost_micros"] = 1
    if fault == "path":
        report["diff"] += "\n+++ b/unknown"
    assert not verified(report)
    with pytest.raises(ValueError):
        draft(report)


def test_fix_workflow():
    with cluster(), TestClient(app) as http:
        storage.migrate()
        key, read, admin, other, foreign, foreign_admin = [
            secrets.token_hex(24) for _ in range(6)
        ]
        storage.provision(key, read, admin)
        storage.provision(other, foreign, foreign_admin)
        demo.seed(key)
        viewer = ("demo", read)
        project = storage.identify(key)
        incidents = http.get("/v1/incidents", auth=viewer).json()
        incident = next(
            i["id"]
            for i in incidents
            if i["operation"] == "login" and i["rule"] == "Index mismatch"
        )
        root = "/v1/incidents/" + incident
        route = root + "/fixes"
        plan = http.get(root + "/fix-plan", auth=viewer).json()
        assert plan["estimate_micros"] == 0 and plan["latest"] is None
        assert http.get(root + "/fix-plan", auth=("demo", foreign)).status_code == 404
        assert http.get("/fixes?incident=" + incident, auth=viewer).status_code == 200

        def post(path, body, token=admin):
            return http.post(
                path, json=body, headers={"Authorization": "Bearer " + token}
            )

        approval = {
            "id": str(uuid4()),
            "trace": plan["trace"],
            "generator": GENERATOR,
            "cap_micros": 0,
            "repository": "sample",
            "commit": "v2",
            "approved": True,
            "allow_fixture": True,
            "revision": plan["revision"],
            "occurrences": plan["occurrences"],
        }
        for field in ["approved", "allow_fixture"]:
            assert post(route, {**approval, field: False}).status_code == 403
        for field, value in [
            ("cap_micros", 1),
            ("cap_micros", -1),
            ("repository", "other"),
            ("commit", "v1"),
            ("generator", "external"),
        ]:
            assert post(route, {**approval, field: value}).status_code == 422
        assert post(route, approval, key).status_code == 401
        assert post(route, approval, foreign_admin).status_code == 404
        assert post(route, {**approval, "trace": str(uuid4())}).status_code == 409
        assert not process_one()
        with ThreadPoolExecutor(3) as pool:
            responses = list(pool.map(lambda _: post(route, approval), range(3)))
        assert [r.status_code for r in responses] == [202] * 3
        url = responses[0].json()["status_url"]
        assert post(route, {**approval, "id": str(uuid4())}).status_code == 409
        assert http.get(url, auth=("demo", foreign)).status_code == 404
        assert post(url + "/decision", {"action": "draft"}).status_code == 409
        assert process_one() and not process_one()
        result = http.get(url, auth=viewer).json()
        assert (
            result["status"] == "completed"
            and result["attempts"] == 1
            and verified(result["report"])
        )
        assert result["actual_micros"] == result["reserved_micros"] == 0
        assert http.get(url + "/draft", auth=viewer).status_code == 409
        assert (
            post(url + "/decision", {"action": "draft"}, foreign_admin).status_code
            == 404
        )
        assert post(url + "/decision", {"action": "draft"}).status_code == 200
        assert post(url + "/decision", {"action": "decline"}).status_code == 409
        assert "+++ b/index-manifest.json" in http.get(url + "/draft", auth=viewer).text

        def enqueue():
            return post(route, {**approval, "id": str(uuid4())}).json()["status_url"]

        cancelled = enqueue()
        lease = jobs.claim()
        assert post(cancelled + "/decision", {"action": "cancel"}).status_code == 200
        jobs.finish(lease, generate())
        assert http.get(cancelled, auth=viewer).json()["status"] == "cancelled"
        failed = enqueue()
        jobs.finish(jobs.claim(), {"rows": []})
        assert http.get(failed, auth=viewer).json()["status"] == "failed"
        assert post(failed + "/decision", {"action": "draft"}).status_code == 409
        retried = enqueue()
        jobs.finish(jobs.claim(), transient=True)
        assert http.get(retried, auth=viewer).json()["status"] == "retrying"
        with storage.connect() as db:
            db.execute(
                "UPDATE fix_jobs SET scheduled=now() WHERE project=%s AND status='retrying'",
                (project,),
            )
        assert process_one()
        assert post(retried + "/decision", {"action": "decline"}).status_code == 200
        assert http.get(retried + "/draft", auth=viewer).status_code == 409
        stale = enqueue()
        lease = jobs.claim()
        with storage.connect() as db:
            db.execute(
                "UPDATE fix_jobs SET deadline=now()-interval '1 minute' WHERE project=%s AND id=%s",
                (project, lease["id"]),
            )
        new = jobs.claim()
        assert new["attempts"] == 2 and new["lease"] != lease["lease"]
        jobs.finish(lease, generate())
        assert http.get(stale, auth=viewer).json()["status"] == "running"
        assert (
            post(
                root + "/triage",
                {"owner": "dev", "status": "Resolved", "expected": plan["revision"]},
            ).status_code
            == 200
        )
        jobs.finish(new, generate())
        assert http.get(stale, auth=viewer).json()["status"] == "expired"
        assert http.get(url + "/draft", auth=viewer).status_code == 409
        assert post(route, {**approval, "id": str(uuid4())}).status_code == 409
