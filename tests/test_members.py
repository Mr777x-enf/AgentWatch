import secrets
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from fastapi.testclient import TestClient

import audit_storage
import demo
import member_storage
import storage
from api import app
from local import cluster


def test_delegated_admin_and_login_budget(monkeypatch):
    with cluster(), TestClient(app) as http:
        owner, viewer, key, other, foreign, foreign_owner = [
            secrets.token_hex(24) for _ in range(6)
        ]
        storage.provision(key, viewer, owner)
        storage.provision(other, foreign, foreign_owner)

        def auth(token):
            return {"Authorization": "Bearer " + token}

        def create(token, name, role):
            return http.post(
                "/v1/members",
                headers=auth(token),
                json={"username": name, "role": role},
            )

        manager = create(owner, "manager", "team_admin").json()
        token = manager["team_key"]
        assert token and manager["triage_key"] is None
        storage.migrate()
        assert (
            http.get("/team", auth=("manager", manager["password"])).status_code == 200
        )
        assert create(token, "elevated", "team_admin").status_code == 403
        assert (
            http.delete("/v1/members/" + manager["id"], headers=auth(token)).status_code
            == 404
        )
        assert http.get("/v1/billing", headers=auth(token)).status_code == 401
        assert http.get("/v1/members", headers=auth(foreign_owner)).json() == []
        child = create(token, "member", "developer").json()
        assert (
            http.delete("/v1/members/" + child["id"], headers=auth(token)).status_code
            == 204
        )
        events = http.get("/v1/audit", headers=auth(token)).json()
        assert [e["actor_id"] for e in events] == [manager["id"], manager["id"], None]
        assert (
            http.delete("/v1/members/" + manager["id"], headers=auth(owner)).status_code
            == 204
        )
        assert http.get("/v1/audit", headers=auth(token)).status_code == 401
        assert (
            http.get("/team", auth=("manager", manager["password"])).status_code == 401
        )
        monkeypatch.setattr(member_storage, "authenticate", lambda *args: None)
        for _ in range(19):
            assert http.get("/team", auth=("someone", "wrong")).status_code == 401
        denied = http.get("/team", auth=("another", "wrong"))
        assert denied.status_code == 429 and denied.headers["retry-after"] == "60"
        with storage.connect() as db:
            db.execute("UPDATE login_windows SET expires=now()-interval '1 second'")
        assert http.get("/team", auth=("someone", "wrong")).status_code == 401
        with ThreadPoolExecutor(4) as pool:
            reservations = list(
                pool.map(member_storage.reserve_login, ["other-source"] * 24)
            )
        assert sum(v is not None for v in reservations) == 20


def test_named_access(monkeypatch):
    with cluster(), TestClient(app) as http:
        key, read, admin, other, foreign, other_admin = [
            secrets.token_hex(24) for _ in range(6)
        ]
        storage.provision(key, read, admin)
        storage.provision(other, foreign, other_admin)
        demo.seed(key)

        def bearer(token):
            return {"Authorization": "Bearer " + token}

        path = "/v1/members"
        assert http.get("/team").status_code == 401
        assert "Team access" in http.get("/team", auth=("demo", read)).text
        for token in (key, read):
            assert http.get(path, headers=bearer(token)).status_code == 401

        def create(name, role):
            return http.post(
                path, headers=bearer(admin), json={"username": name, "role": role}
            )

        assert create("demo", "viewer").status_code == 409
        assert create("test", "admin").status_code == 422
        reader = create("first", "viewer").json()
        assert reader["triage_key"] is None
        response = create("second", "developer")
        assert (
            response.status_code == 201
            and response.headers["cache-control"] == "no-store"
        )
        developer = response.json()
        assert create("second", "viewer").status_code == 409
        assert http.get(path, headers=bearer(other_admin)).json() == []
        listing = http.get(path, headers=bearer(admin))
        assert (
            len(listing.json()) == 2
            and "password" not in listing.text
            and "triage_key" not in listing.text
        )
        for account in (reader, developer):
            credentials = (account["username"], account["password"])
            assert "Index mismatch" in http.get("/dashboard", auth=credentials).text
        assert http.get("/", auth=("second", reader["password"])).status_code == 401
        triage = developer["triage_key"]
        assert http.get(path, headers=bearer(triage)).status_code == 401
        assert http.get("/v1/billing", headers=bearer(triage)).status_code == 401
        incident = http.get("/v1/incidents", auth=credentials).json()[0]
        route = "/v1/incidents/" + incident["id"] + "/triage"

        def change(token):
            return http.post(
                route,
                headers=bearer(token),
                json={"owner": "second", "status": "Resolved", "expected": 1},
            )

        assert change(reader["password"]).status_code == 401
        assert change(other_admin).status_code == 404

        def fail_audit(*args, **kwargs):
            raise psycopg.OperationalError("simulated unavailable audit")

        with monkeypatch.context() as patch:
            patch.setattr(audit_storage, "record", fail_audit)
            assert change(triage).status_code == 503
            assert create("rollback", "viewer").status_code == 503
            assert (
                http.delete(
                    path + "/" + developer["id"], headers=bearer(admin)
                ).status_code
                == 503
            )
        assert len(http.get(path, headers=bearer(admin)).json()) == 2
        assert change(triage).status_code == 200
        assert change(triage).status_code == 409
        uri = path + "/" + developer["id"]
        assert http.delete(uri, headers=bearer(other_admin)).status_code == 404
        assert http.delete(uri, headers=bearer(admin)).status_code == 204
        assert change(triage).status_code == 401
        assert http.get("/dashboard", auth=credentials).status_code == 401
        assert http.get("/v1/audit", headers=bearer(other_admin)).json() == []
        for denied in (key, read, triage, reader["password"]):
            assert http.get("/v1/audit", headers=bearer(denied)).status_code == 401
        audit = http.get("/v1/audit", headers=bearer(admin))
        assert audit.headers["cache-control"] == "no-store"
        events = audit.json()
        assert [e["action"] for e in events] == [
            "member.revoked",
            "incident.triaged",
            "member.created",
            "member.created",
        ]
        assert events[1]["actor_id"] == events[0]["target_id"] == developer["id"]
        assert events[1]["revision"] == 2 and events[1]["target_id"] == incident["id"]
        assert events[0]["actor_id"] is None and events[0]["member_role"] == "developer"
        assert all(
            value not in audit.text
            for value in (key, read, triage, admin, developer["password"], "second")
        )
        with pytest.raises(psycopg.errors.RaiseException), storage.connect() as db:
            db.execute(
                "DELETE FROM project_audit WHERE project=%s", (storage.identify(key),)
            )
