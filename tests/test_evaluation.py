"""Ground-truth semantics and isolated API acceptance."""

import secrets
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import storage
from api import app
from evaluation import Case, Run, compare, evaluate
from local import cluster

SCOPE = {"repository": "demo", "commit_sha": "abc"}
CASE = {
    **SCOPE,
    "id": "login",
    "question": "Where is login?",
    "expected_file": "login.py",
    "reference_answer": "correct",
}
DATA = {"name": "Auth", "cases": [CASE]}


def scored(ranking, case=CASE):
    run = Run.model_validate(
        {
            "id": uuid4(),
            "label": "Test",
            "observations": [
                {**SCOPE, "case_id": "login", "ranked": ranking, "answer": "wrong"}
            ],
        }
    )
    return evaluate([Case.model_validate(case)], run)


@pytest.mark.parametrize(("position", "rr"), [(1, 1), (2, 0.5), (5, 0.2), (6, 0)])
def test_rank_cutoff(position, rr):
    report = scored([{"file": "other"}] * (position - 1) + [{"file": "login.py"}] * 2)
    assert report["hit5"] == int(position <= 5) and report["mrr5"] == rr
    assert report["exact_match"] == 0


def test_absence_and_miss():
    assert scored([])["mrr5"] == 0
    assert scored([{"file": "login.py.bak"}])["hit5"] == 0
    assert scored(None)["mrr5"] is None
    assert scored([], {**CASE, "expected_file": None})["scored"] == 0
    assert (
        scored([{"file": "login.py"}], {**CASE, "expected_symbol": "login"})["hit5"]
        is None
    )
    assert not compare(scored(None), scored([]))["complete"]
    assert compare(scored([]), scored([{"file": "login.py"}]))["mrr_delta"] == 1


def test_mixed_denominator():
    cases = [Case.model_validate({**CASE, "id": key}) for key in ("a", "b", "c")]
    run = Run.model_validate(
        {
            "id": uuid4(),
            "label": "Mixed",
            "observations": [
                {
                    **SCOPE,
                    "case_id": "a",
                    "ranked": [{"file": "x"}, {"file": "login.py"}],
                },
                {**SCOPE, "case_id": "b", "ranked": []},
            ],
        }
    )
    report = evaluate(cases, run)
    assert (report["hit5"], report["mrr5"], report["scored"], report["total"]) == (
        0.5,
        0.25,
        2,
        3,
    )
    assert report["exact_match"] is None


def test_versioned_evaluations(monkeypatch):
    monkeypatch.delenv("AGENTWATCH_REQUIRE_LIVE_ACTOR", raising=False)
    monkeypatch.delenv("AGENTWATCH_JUDGE", raising=False)
    with cluster(), TestClient(app) as http:
        storage.migrate()
        key, read, admin, other, foreign, foreign_admin = [
            secrets.token_hex(20) for _ in range(6)
        ]
        storage.provision(key, read, admin)
        storage.provision(other, foreign, foreign_admin)

        def post(path, payload, token=admin):
            return http.post(
                path, json=payload, headers={"Authorization": "Bearer " + token}
            )

        auth = ("demo", read)
        denied = ("demo", foreign)
        root = "/v1/datasets"
        assert post(root, DATA, key).status_code == 401
        assert post(root, {**DATA, "cases": [CASE, CASE]}).status_code == 422
        assert "No datasets yet" in http.get("/evaluations", auth=auth).text
        created = post(root, DATA)
        assert created.status_code == 201
        dataset = created.json()["id"]
        versions = f"{root}/{dataset}/versions"
        assert post(versions + "?expected=1", DATA, foreign_admin).status_code == 404
        edit = {**DATA, "cases": [{**CASE, "question": "New question"}]}
        assert post(versions + "?expected=1", edit).json()["version"] == 2
        assert post(versions + "?expected=1", DATA).status_code == 409
        assert (
            http.get(versions + "/1", auth=auth).json()["cases"][0]["question"]
            == CASE["question"]
        )
        assert http.get(versions + "/1", auth=denied).status_code == 404
        assert not http.get(root, auth=denied).json()
        path = versions + "/1/runs"
        obs = {**SCOPE, "case_id": "login", "ranked": [], "answer": "wrong"}
        run: dict = {"id": str(uuid4()), "label": "Trial", "observations": [obs]}
        for invalid in (
            [obs, obs],
            [{**obs, "repository": "elsewhere"}],
            [{**obs, "commit_sha": "bad"}],
            [{**obs, "case_id": "absent"}],
        ):
            assert post(path, {**run, "observations": invalid}).status_code == 422
        assert post(path, run, foreign_admin).status_code == 404
        response = post(path, run)
        assert response.status_code == 200, (
            f"Evaluation creation returned HTTP {response.status_code}"
        )
        report = response.json().get("report")
        assert isinstance(report, dict), "Evaluation creation omitted the report"
        assert report["hit5"] == 0
        assert post(path, run).status_code == 200
        assert post(path, {**run, "label": "Changed"}).status_code == 409
        detail = "/v1/evaluations/" + run["id"]
        import billing_storage as ledger

        target = detail + "/trial"
        approval = {"approved": True, "cap_micros": 1000}
        assert post(target, approval, key).status_code == 401
        assert post(target, approval, foreign_admin).status_code == 404
        assert post(target, {**approval, "approved": False}).status_code == 403
        assert post(target, approval).status_code == 409
        owner = storage.identify(key)
        assert owner
        import httpx

        from live_provider import MODEL, QUOTE

        live_run = {
            **run,
            "id": str(uuid4()),
            "observations": [
                {**obs, "ranked": [{"file": "private.py", "excerpt": "example"}]}
            ],
        }
        assert post(path, live_run).status_code == 200
        endpoint = "/v1/evaluations/" + live_run["id"] + "/live"
        consent = {
            "model": MODEL,
            "case_id": "login",
            "approve_export": True,
            "approve_charge": True,
            "cap_micros": QUOTE,
        }
        calls = []

        def fake_send(client, url, **kwargs):
            json = kwargs["json"]
            calls.append(url)
            if len(calls) > 1:
                raise httpx.ReadTimeout("simulated timeout")
            assert "private.py" not in str(json) and "Where is login?" not in str(json)
            return httpx.Response(
                200,
                json={
                    "model": MODEL,
                    "choices": [
                        {"finish_reason": "stop", "message": {"content": "uncertain"}}
                    ],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 3},
                },
            )

        with monkeypatch.context() as patch:

            class FakeClient(httpx.Client):
                post = fake_send

            patch.setattr("live_provider.httpx.Client", FakeClient)
            patch.delenv("AGENTWATCH_LIVE_PROJECT", raising=False)
            preview = f"/evaluations?dataset={dataset}&version=1&run=" + live_run["id"]
            disabled = http.get(preview, auth=auth).text
            assert "Look up receipt" in disabled and "Send paid check" not in disabled
            assert post(endpoint, consent).status_code == 503
            patch.setenv("AGENTWATCH_LIVE_PROJECT", str(owner))
            patch.setenv("OPENAI_API_KEY", "test-only")
            patch.delenv("AGENTWATCH_LIVE_MONTHLY_MICROS", raising=False)
            assert "Not enough monthly budget" in http.get(preview, auth=auth).text
            patch.setenv("AGENTWATCH_LIVE_MONTHLY_MICROS", str(QUOTE))
            enabled = http.get(preview, auth=auth).text
            assert "Send paid check" in enabled and "test-only" not in enabled
            assert "USD 0.302304" in enabled
            assert (
                http.post(
                    endpoint,
                    json=consent,
                    headers={
                        "Authorization": "Bearer " + admin,
                        "X-Preview-Project": str(uuid4()),
                    },
                ).status_code
                == 404
            )
            for change in (
                {"approve_export": False},
                {"approve_charge": False},
                {"cap_micros": QUOTE - 1},
                {"model": "other"},
            ):
                assert post(endpoint, {**consent, **change}).status_code == 403
            assert post(endpoint, consent, foreign_admin).status_code == 503
            assert post(endpoint, consent, key).status_code == 401
            assert not calls
            patch.setenv("AGENTWATCH_LIVE_MONTHLY_MICROS", "0")
            assert post(endpoint, consent).status_code == 429
            assert not calls
            patch.setenv("AGENTWATCH_LIVE_MONTHLY_MICROS", str(QUOTE + 89))
            import member_storage

            approver = member_storage.create(owner, "approver", "team_admin")
            reviewer = member_storage.create(owner, "reviewer", "team_admin")
            outsider = member_storage.create(
                storage.identify(other), "outside", "team_admin"
            )

            def named(url, body, actor):
                return http.post(
                    url,
                    json=body,
                    headers={
                        "Authorization": "Bearer " + admin,
                        "X-Team-Key": actor["team_key"],
                    },
                )

            assert post(endpoint, consent, approver["team_key"]).status_code == 401
            assert named(endpoint, consent, outsider).status_code == 403
            assert not calls
            patch.setenv("AGENTWATCH_REQUIRE_LIVE_ACTOR", "1")
            assert post(endpoint, consent).status_code == 403
            assert not calls
            saved = named(endpoint, consent, approver).json()
            patch.setenv("AGENTWATCH_REQUIRE_LIVE_ACTOR", "0")
            assert saved["verdict"] == "uncertain"
            assert post(endpoint, consent).json() == saved
            assert len(calls) == 1
            second = {**live_run, "id": str(uuid4())}
            assert post(path, second).status_code == 200
            uncertain = "/v1/evaluations/" + second["id"] + "/live"
            assert post(uncertain, consent).json()["state"] == "unknown"
            assert post(uncertain, consent).json()["state"] == "unknown"
            assert len(calls) == 2
            reconcile = uncertain + "/login/reconcile"
            verified = {"verified": True, "amount_micros": 0}
            assert post(reconcile, verified, foreign_admin).status_code == 404
            assert post(reconcile, {**verified, "verified": False}).status_code == 403
            assert post(reconcile, verified).status_code == 409
            with storage.connect() as db:
                db.execute(
                    "UPDATE live_checks SET created=now()-interval '11 minutes' WHERE project=%s AND run=%s",
                    (owner, second["id"]),
                )
            assert member_storage.revoke(owner, approver["id"])
            assert named(reconcile, verified, approver).status_code == 403
            patch.setenv("AGENTWATCH_REQUIRE_LIVE_ACTOR", "1")
            assert post(reconcile, verified).status_code == 403
            assert (
                http.get(
                    uncertain + "/login", headers={"Authorization": "Bearer " + admin}
                ).status_code
                == 200
            )
            resolved = named(reconcile, verified, reviewer).json()
            patch.setenv("AGENTWATCH_REQUIRE_LIVE_ACTOR", "0")
            assert resolved["state"] == "reconciled"
            assert post(reconcile, verified).json() == resolved
            assert post(reconcile, {**verified, "amount_micros": 1}).status_code == 409
            assert post(uncertain, consent).json() == resolved
            from concurrent.futures import ThreadPoolExecutor

            targets = []
            for _ in range(2):
                candidate = {**live_run, "id": str(uuid4())}
                assert post(path, candidate).status_code == 200
                targets.append("/v1/evaluations/" + candidate["id"] + "/live")
            with ThreadPoolExecutor(2) as workers:
                assert sorted(
                    workers.map(lambda url: post(url, consent).status_code, targets)
                ) == [200, 429]
            assert len(calls) == 3
            queue = "/v1/live/receipts"
            assert post(queue, {}, key).status_code == 401
            assert post(queue, {"history": True}, foreign_admin).json()["items"] == []
            pending = post(queue, {"query": "LOG"}).json()["items"]
            assert len(pending) == 1 and pending[0]["case_id"] == "login"
            assert post(queue, {"query": "_"}).json()["items"] == []
            history = post(queue, {"history": True, "query": second["id"]}).json()[
                "items"
            ]
            assert [e["action"] for e in history] == ["reconciled", "claimed"]
            assert history[0]["amount_micros"] == 0
            assert history[0]["actor_name"] == "reviewer"
            assert history[1]["actor_kind"] == "shared"
            events = post(queue, {"history": True, "query": live_run["id"]}).json()[
                "items"
            ]
            assert events[0]["actor_kind"] == "system"
            assert events[1]["actor_id"] == str(approver["id"])
            assert events[1]["actor_name"] == "approver"
            actor_filter = {"history": True, "actor_id": str(approver["id"])}
            assert post(queue, actor_filter).json()["items"] == [events[1]]
            assert post(queue, actor_filter, foreign_admin).json()["items"] == []
            assert (
                post(queue, {**actor_filter, "query": second["id"]}).json()["items"]
                == []
            )
            assert post(queue, {"actor_id": "bad"}).status_code == 422
            assert len(post(queue, {"history": True}).json()["items"]) == 5
            assert (
                post(
                    queue,
                    {
                        "history": True,
                        "before": history[0]["sequence"],
                        "query": second["id"],
                    },
                ).json()["items"]
                == history[1:]
            )
            import psycopg

            with pytest.raises(psycopg.errors.RaiseException), storage.connect() as db:
                db.execute("DELETE FROM live_audit WHERE project=%s", (owner,))
            assert (
                http.get(
                    endpoint + "/login",
                    headers={"Authorization": "Bearer " + foreign_admin},
                ).status_code
                == 404
            )
        ledger.post(owner, uuid4(), "invoice", ledger.GRANT, "invoice")
        assert post(target, {**approval, "cap_micros": 999}).status_code == 409
        receipt = post(target, approval).json()
        assert receipt["state"] == "completed" and receipt["reserved"] == 1000
        assert post(target, approval).json() == receipt
        assert post(target, {**approval, "cap_micros": 2000}).status_code == 409
        with storage.connect() as db:
            assert ledger.balances(db, owner, ledger.month()) == (
                0,
                ledger.GRANT - 1000,
            )
        review = {"case_id": "login", "verdict": "incorrect"}
        assert post(detail + "/reviews", review, foreign_admin).status_code == 404
        assert post(detail + "/reviews", review).status_code == 200
        assert http.get(detail, auth=auth).json()["reviews"] == {"login": "incorrect"}
        assert http.get(detail, auth=denied).status_code == 404
        page = f"/evaluations?dataset={dataset}&version=1&run=" + run["id"]
        assert http.get(page, auth=denied).status_code == 404
        assert http.get(page, auth=auth).text.count("Human review: incorrect") == 1
        assert (
            http.get(page.replace("version=1", "version=2"), auth=auth).status_code
            == 404
        )

        from evaluation_storage import budgets

        request = {"population": "random", "count": 1}
        assert post(detail + "/samples", request, foreign_admin).status_code == 404
        assert post(detail + "/samples", request, key).status_code == 401
        first = post(detail + "/samples", request)
        assert (
            first.status_code == 200
            and first.json()["results"][0]["reference_match"] is False
        )
        assert post(detail + "/samples", request).json() == first.json()
        assert post(detail + "/samples", {**request, "count": 2}).status_code == 409
        project = storage.identify(key)
        assert budgets(project)["random"]["used"] == 1
        with storage.connect() as db:
            db.execute(
                "UPDATE evaluation_allowances SET allowance=2 WHERE project=%s",
                (project,),
            )
        paths = []
        for _ in range(4):
            other_run = {**run, "id": str(uuid4())}
            assert post(path, other_run).status_code == 200
            paths.append("/v1/evaluations/" + other_run["id"] + "/samples")
        monkeypatch.setenv("AGENTWATCH_JUDGE", "invalid-private-setting")
        assert post(detail + "/samples", request).json() == first.json()
        failure = post(paths[0], request)
        assert (
            failure.status_code == 503 and "invalid-private-setting" not in failure.text
        )
        assert budgets(project)["random"]["used"] == 1
        assert "offline judge unavailable" in http.get(page, auth=auth).text
        monkeypatch.setenv("AGENTWATCH_JUDGE", "local/normalized-v1")
        assert "local/normalized-v1" in http.get(page, auth=auth).text
        with ThreadPoolExecutor(4) as pool:
            codes = list(
                pool.map(lambda target: post(target, request).status_code, paths)
            )
        assert sorted(codes) == [200, 429, 429, 429]
        from judging import ProviderUnavailable

        def unavailable(*args):
            raise ProviderUnavailable

        with monkeypatch.context() as patch:
            patch.setattr("trial_storage.assess_cases", unavailable)
            failed = paths[0].removesuffix("samples") + "trial"
            assert post(failed, approval).json()["state"] == "failed"
        assert post(failed, approval).json()["state"] == "failed"
        import trial_storage

        late = paths[1].removesuffix("samples") + "trial"
        original = trial_storage.assess_cases
        other_project = storage.identify(other)
        assert other_project

        def delayed(*args):
            assert trial_storage.recover_interrupted(owner) == 0
            with storage.connect() as db:
                db.execute(
                    """UPDATE provider_trials SET created=now()-interval '6 minutes'
                    WHERE project=%s AND state='running'""",
                    (owner,),
                )
            assert trial_storage.recover_interrupted(other_project) == 0
            with ThreadPoolExecutor(2) as workers:
                recovered = list(
                    workers.map(trial_storage.recover_interrupted, [owner, owner])
                )
            assert sorted(recovered) == [0, 1]
            return original(*args)

        with monkeypatch.context() as patch:
            patch.setattr("trial_storage.assess_cases", delayed)
            recovered_trial = post(late, approval).json()
        assert (
            recovered_trial["state"] == "failed" and recovered_trial["results"] is None
        )
        assert post(late, approval).json() == recovered_trial
        with storage.connect() as db:
            assert ledger.balances(db, owner, ledger.month()) == (
                0,
                ledger.GRANT - 1000,
            )
        assert "1000 micro-USD reserved at approval" in http.get(page, auth=auth).text
        assert (
            post(
                detail + "/samples", {"population": "suspicious", "count": 1}
            ).status_code
            == 200
        )
        assert budgets(project)["suspicious"]["used"] == 1
        assert budgets(project)["random"]["used"] == 2
        assert "local/literal-v1" in http.get(page, auth=auth).text


def test_judge_abstention():
    from evaluation import Observation
    from judging import LiteralJudge, Sample, select_cases

    case = Case.model_validate(CASE)
    obs = Observation.model_validate(
        {
            **SCOPE,
            "case_id": "login",
            "answer": "correct",
            "ranked": [{"file": "other", "excerpt": "correct"}],
        }
    )
    judge = LiteralJudge()
    assert judge.assess(case, obs).support_rank == 1
    obs.ranked = None
    assert judge.assess(case, obs).support_rank is None
    assert not select_cases(
        [{"case_id": "login", "hit": 1, "exact_match": True}],
        [obs.model_dump()],
        Sample(population="suspicious", count=1),
    )


def test_normalized_transport():
    from evaluation import Observation
    from judging import NormalizedJudge, ProviderUnavailable

    case = Case.model_validate(CASE)
    obs = Observation.model_validate(
        {
            **SCOPE,
            "case_id": "login",
            "answer": "Correct  Answer",
            "ranked": [
                {"file": "empty"},
                {"file": "hit", "excerpt": "correct\nanswer"},
            ],
        }
    )
    result = NormalizedJudge().assess(case, obs)
    assert result.support_rank == 2 and result.reference_match is False
    assert result.cost_micros == 0
    for bad in [
        {"case_id": "wrong", "rank": 2},
        {"case_id": "login", "rank": 3},
        {"case_id": "login", "rank": True},
        {"case_id": "login", "rank": 2, "cost": 1},
    ]:
        with pytest.raises(ProviderUnavailable):
            NormalizedJudge(lambda request, value=bad: value).assess(case, obs)
