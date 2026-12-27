import secrets
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

import billing_storage as ledger
import storage
from api import app
from local import cluster


def test_sandbox(monkeypatch):
    with cluster(), TestClient(app) as client:
        storage.migrate()
        storage.migrate()
        key, read, owner, key2, read2, other = [secrets.token_hex(24) for _ in range(6)]
        storage.provision(key, read, owner)
        storage.provision(key2, read2, other)
        project = storage.identify(key)
        cycle = 100
        monkeypatch.setattr(ledger, "month", lambda: cycle)

        def auth(token):
            return {"Authorization": "Bearer " + token}

        def post(action, amount, id=None, token=owner, approved=True):
            return client.post(
                "/v1/billing/events",
                headers=auth(token),
                json={
                    "id": str(id or uuid4()),
                    "action": action,
                    "amount_micros": amount,
                    "approved": approved,
                },
            )

        def balance():
            return ledger.summary(project)["available_micros"]

        grant = ledger.GRANT
        assert post("invoice", grant, token=key).status_code == 401
        assert post("invoice", grant, approved=False).status_code == 403
        invoice = uuid4()
        assert (
            post("invoice", grant, invoice).json()
            == post("invoice", grant, invoice).json()
        )
        assert post("invoice", grant).status_code == 409
        assert balance() == grant
        assert (
            client.get("/v1/billing", headers=auth(other)).json()["available_micros"]
            == 0
        )
        path = "/v1/billing/members"
        for role in ("viewer", "developer", "admin"):
            member = client.post(path, headers=auth(owner), json={"role": role}).json()
            token = member["token"]
            trial = uuid4()
            hold = post("hold", 1, trial, token)
            if role == "viewer":
                assert hold.status_code == 403
            else:
                assert hold.status_code == 200
                if role == "developer":
                    assert post("completed", 1, trial, token).status_code == 403
                assert post("failed", 0, trial).status_code == 200
            assert post("invoice", grant, token=token).status_code == (
                409 if role == "admin" else 403
            )
            assert (
                client.post(
                    path, headers=auth(token), json={"role": "admin"}
                ).status_code
                == 403
            )
            uri = path + "/" + member["id"]
            assert client.delete(uri, headers=auth(other)).status_code == 404
            assert client.delete(uri, headers=auth(owner)).status_code == 204
            assert client.get("/v1/billing", headers=auth(token)).status_code == 401
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda _: post("hold", grant), range(4)))
        assert sorted(r.status_code for r in results) == [200, 409, 409, 409]
        job = next(r.json()["id"] for r in results if r.is_success)
        assert balance() == 0
        assert post("hold", grant, job).is_success
        assert post("completed", 1, job, other).status_code == 409
        assert post("failed", grant + 1, job).status_code == 409
        assert post("failed", 50, job).is_success
        assert post("failed", 50, job).is_success
        assert post("completed", 50, job).status_code == 409
        assert balance() == grant - 50
        cycle += 1
        assert post("invoice", grant).is_success
        assert balance() == 2 * grant - 50
        pending = uuid4()
        assert post("hold", grant, pending).is_success
        assert ledger.summary(project)["expiring_micros"] == 0
        cycle += 1
        assert post("cancelled", 0, pending).is_success
        assert balance() == grant
        assert post("invoice", grant).is_success
        assert balance() == 2 * grant
        job = uuid4()
        assert post("hold", grant + 100, job).is_success
        assert post("completed", grant - 100, job).is_success
        assert ledger.summary(project)["expiring_micros"] == 100
        page = client.get("/billing", auth=("demo", read))
        assert "$10.000100" in page.text
        assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
        cycle += 2
        assert balance() == 0
        with pytest.raises(psycopg.Error), storage.connect() as db:
            db.execute("DELETE FROM credit_events WHERE project=%s", (project,))
