"""Deterministic evaluation of explicitly supplied, repository-scoped observations."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

EVALUATOR = "retrieval-exact/v1"
Label = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=128, pattern=r"^[^\x00-\x1f]+$"
    ),
]
Text = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=4000, pattern=r"^[^\x00]+$"
    ),
]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_.-]{1,64}$")]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Case(StrictModel):
    id: Identifier
    question: Text
    repository: Label
    commit_sha: Label
    expected_file: Label | None = None
    expected_symbol: Label | None = None
    reference_answer: Text | None = None
    tags: list[Identifier] = Field(default_factory=list, max_length=16)


class Dataset(StrictModel):
    name: Label
    cases: list[Case] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_cases(self):
        if len({c.id for c in self.cases}) != len(self.cases):
            raise ValueError("duplicate case")
        return self


class Result(StrictModel):
    excerpt: Text | None = None
    file: Label
    symbol: Label | None = None


class Observation(StrictModel):
    case_id: Identifier
    repository: Label
    commit_sha: Label
    ranked: list[Result] | None = Field(None, max_length=100)
    answer: Text | None = None


class Run(StrictModel):
    id: UUID
    label: Label
    observations: list[Observation] = Field(max_length=100)


class Review(StrictModel):
    case_id: Identifier
    verdict: Literal["correct", "incorrect", "uncertain"]


def score(case: Case, obs: Observation | None) -> dict:
    """Null means unavailable. A measured empty ranking is a real miss."""
    if obs and (case.repository, case.commit_sha) != (obs.repository, obs.commit_sha):
        raise ValueError("repository or commit mismatch")
    rank = None
    reason = None
    if not case.expected_file and not case.expected_symbol:
        reason = "Missing relevance label"
    elif obs is None or obs.ranked is None:
        reason = "Ranking unavailable"
    else:
        for i, item in enumerate(obs.ranked[:5], 1):
            if case.expected_file and item.file != case.expected_file:
                continue
            if case.expected_symbol and item.symbol is None:
                reason = "Symbol evidence unavailable"
                break
            if case.expected_symbol and item.symbol != case.expected_symbol:
                continue
            rank = i
            break
    exact = None
    if obs and obs.answer and case.reference_answer:
        exact = obs.answer == case.reference_answer
    return {
        "case_id": case.id,
        "rank": rank,
        "hit": None if reason else int(rank is not None),
        "rr": None if reason else (1 / rank if rank else 0.0),
        "unavailable": reason,
        "exact_match": exact,
    }


def evaluate(cases: list[Case], run: Run) -> dict:
    observed = {o.case_id: o for o in run.observations}
    if len(observed) != len(run.observations) or observed.keys() - {
        c.id for c in cases
    }:
        raise ValueError("duplicate or unknown observation")
    rows = [score(c, observed.get(c.id)) for c in cases]
    measured = [r for r in rows if r["hit"] is not None]
    answers = [r["exact_match"] for r in rows if r["exact_match"] is not None]
    n = len(measured)
    return {
        "rows": rows,
        "scored": n,
        "total": len(rows),
        "hit5": sum(r["hit"] for r in measured) / n if n else None,
        "mrr5": sum(r["rr"] for r in measured) / n if n else None,
        "answer_count": len(answers),
        "exact_match": sum(answers) / len(answers) if answers else None,
    }


def compare(baseline: dict, candidate: dict) -> dict:
    """Only compute differences over identical measurable case sets."""
    before = {row["case_id"]: row for row in baseline["rows"]}
    changed = []
    for row in candidate["rows"]:
        old = before[row["case_id"]]
        if row["rr"] != old["rr"] or row["exact_match"] != old["exact_match"]:
            changed.append(row["case_id"])
    comparable = all(
        r["hit"] is not None and before[r["case_id"]]["hit"] is not None
        for r in candidate["rows"]
    )
    return {
        "complete": comparable,
        "changed": changed,
        "hit_delta": candidate["hit5"] - baseline["hit5"] if comparable else None,
        "mrr_delta": candidate["mrr5"] - baseline["mrr5"] if comparable else None,
    }
