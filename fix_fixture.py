"""Trusted, fixed-input runner. Never import, execute or fetch customer code."""

import json
from difflib import unified_diff

GENERATOR = "offline/index-manifest-v1"
FILE = "index-manifest.json"
BASE = {"repository": "sample", "login_versions": ["v1"]}
TARGET = {**BASE, "login_versions": ["v1", "v2"]}
CASES: tuple[tuple[str, str, str, str, list[str]], ...] = (
    ("Login", "sample", "v2", "login", ["login.py"]),
    ("Existing search", "sample", "v2", "docs", ["guide"]),
    ("Missing index", "sample", "v3", "login", []),
    ("Foreign repository", "private", "v2", "login", []),
    ("Earlier commit", "sample", "v1", "login", ["old"]),
)


def manifest(data: dict) -> list[str]:
    return (json.dumps(data, indent=2, sort_keys=True) + "\n").splitlines(keepends=True)


def patch() -> str:
    return "".join(
        unified_diff(
            manifest(BASE), manifest(TARGET), fromfile="a/" + FILE, tofile="b/" + FILE
        )
    )


def lookup(config: dict, repo: str, version: str, query: str) -> list[str]:
    if repo != config["repository"]:
        return []
    index = {
        ("sample", "v2", "docs"): ["guide"],
        ("private", "v2", "login"): ["restricted"],
    }
    for revision in config["login_versions"]:
        index["sample", revision, "login"] = ["old" if revision == "v1" else "login.py"]
    return index.get((repo, version, query), [])


def generate() -> dict:
    rows = []
    for label, repo, version, query, expected in CASES:
        before = lookup(BASE, repo, version, query)
        after = lookup(TARGET, repo, version, query)
        rows.append(
            {"case": label, "before": before, "after": after, "expected": expected}
        )
    return {"diff": patch(), "rows": rows, "generator": GENERATOR, "cost_micros": 0}


def verified(report: dict) -> bool:
    """Reject a changed patch, unexpected result, incomplete run or nonzero cost."""
    if (
        not isinstance(report, dict)
        or report.get("generator") != GENERATOR
        or report.get("diff") != patch()
    ):
        return False
    if type(report.get("cost_micros")) is not int or report["cost_micros"] != 0:
        return False
    rows = report.get("rows")
    if not isinstance(rows, list) or len(rows) != len(CASES):
        return False
    for row, (label, repo, version, query, expected) in zip(rows, CASES, strict=True):
        if row != {
            "case": label,
            "before": lookup(BASE, repo, version, query),
            "after": expected,
            "expected": expected,
        }:
            return False
    return rows[0]["before"] != rows[0]["after"]


def draft(report: dict) -> str:
    if not verified(report):
        raise ValueError("unverified patch")
    return f"""# Index login for sample v2

Synthetic repository only. Add the missing v2 login entry without dropping v1.
Five fixture checks passed: login, existing search, missing index, foreign repository and earlier commit.
Answer generation and live systems were not tested. Roll back by reverting the manifest change.

```diff
{report["diff"]}```
"""


if __name__ == "__main__":
    print(json.dumps(generate()))
