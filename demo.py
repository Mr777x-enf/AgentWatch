"""Controlled examples; no customer repository or model involved."""

from agentwatch import Client, Policy

QUESTION = "Why is login failing?"
ANSWER = "The JWT token has expired."


def lookup(index, repo, commit, query):
    if repo != "sample":
        return []
    return index.get((repo, commit, query), [])


def comparison():
    baseline = {
        ("sample", "v1", "login"): ["old"],
        ("sample", "v2", "docs"): ["guide"],
        ("private", "v2", "login"): ["restricted"],
    }
    candidate = {**baseline, ("sample", "v2", "login"): ["login.py"]}
    cases = [
        ("Login", "sample", "v2", "login", ["login.py"]),
        ("Existing search", "sample", "v2", "docs", ["guide"]),
        ("Missing index", "sample", "v3", "login", []),
        ("Other repository", "private", "v2", "login", []),
        ("Earlier commit", "sample", "v1", "login", ["old"]),
    ]
    return [
        (
            label,
            lookup(baseline, r, c, q) == expected,
            lookup(candidate, r, c, q) == expected,
        )
        for label, r, c, q, expected in cases
    ]


def seed(key):
    from fastapi.testclient import TestClient

    from api import app

    with TestClient(app) as http:

        def deliver(body):
            response = http.post(
                "/v1/ingest/traces",
                content=body,
                headers={
                    "Authorization": "Bearer " + key,
                    "Content-Type": "application/json",
                },
            ).raise_for_status()
            import json
            import uuid

            import storage

            if json.loads(body)["operation"] == "login":
                app.state.login_id = uuid.UUID(response.json()["id"])
                app.state.demo_project = storage.identify(key)

        def metrics(body):
            http.post(
                "/v1/ingest/metrics",
                content=body,
                headers={
                    "Authorization": "Bearer " + key,
                    "Content-Type": "application/json",
                },
            ).raise_for_status()

        client = Client(
            "http://127.0.0.1",
            key,
            transport=deliver,
            policy=Policy(ordinary_rate=1),
            metrics_transport=metrics,
        )
        for count, missing, ignored in [
            (2, False, False),
            (0, True, False),
            (1, False, True),
        ]:
            with client.start_trace(
                "search", environment="test", release="v1" if count == 2 else "v2"
            ) as t:
                with t.span("vector_search", result_count=count, missing_file=missing):
                    pass
                with t.span("generation", ignored=ignored):
                    pass
        for n in (1, 3):
            with client.start_trace(
                "agent", environment="test", release=f"v{1 if n == 1 else 2}"
            ) as t:
                for _ in range(n):
                    with t.span(
                        "tool",
                        invalid=n == 1,
                        no_progress=n == 3,
                        latency_ms=120,
                        cost_micros=40,
                    ):
                        pass
        with client.start_trace("login", environment="test", release="v2") as t:
            with t.span("vector_search", result_count=0, requested="v2", indexed="v1"):
                pass
            with t.span("generation"):
                pass
        if not client.close(15) or client.sent != 6 or client.metrics_lost:
            raise RuntimeError("fixture ingestion failed")

    from fix_storage import bind_fixture

    bind_fixture(app.state.demo_project, app.state.login_id)
    seed_evaluations(app.state.demo_project)


def seed_evaluations(project):
    from uuid import uuid4

    from evaluation import Dataset, Run
    from evaluation_storage import execute, publish

    scope = {"repository": "sample", "commit_sha": "v2"}
    cases: list[dict] = [
        {
            **scope,
            "id": "login",
            "question": QUESTION,
            "expected_file": "login.py",
            "reference_answer": "The account lookup uses the wrong identifier.",
            "tags": ["authentication"],
        },
        {
            **scope,
            "id": "docs",
            "question": "Where is the guide?",
            "expected_file": "guide.md",
        },
        {
            **scope,
            "id": "billing",
            "question": "Where is the invoice total calculated?",
            "expected_file": "billing.py",
        },
    ]
    dataset = publish(
        project,
        Dataset.model_validate(
            {"name": "Synthetic · Repository search", "cases": cases}
        ),
    )
    for label, files in [
        ("Baseline", [[], ["guide.md"], ["other.py", "billing.py"]]),
        ("Re-indexed", [["login.py"], ["guide.md"], ["other.py", "billing.py"]]),
    ]:
        observations = [
            {
                **scope,
                "case_id": c["id"],
                "ranked": [{"file": f} for f in ranking],
                "answer": ANSWER if c["id"] == "login" else None,
            }
            for c, ranking in zip(cases, files, strict=True)
        ]
        execute(
            project,
            dataset["id"],
            1,
            Run.model_validate(
                {"id": uuid4(), "label": label, "observations": observations}
            ),
        )
