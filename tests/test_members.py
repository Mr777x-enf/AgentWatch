import secrets

from fastapi.testclient import TestClient

import demo
import storage
from api import app
from local import cluster


def test_named_access():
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
        assert change(triage).status_code == 200
        uri = path + "/" + developer["id"]
        assert http.delete(uri, headers=bearer(other_admin)).status_code == 404
        assert http.delete(uri, headers=bearer(admin)).status_code == 204
        assert change(triage).status_code == 401
        assert http.get("/dashboard", auth=credentials).status_code == 401
