"""Offline evaluation contract. No network, inferred semantics or hidden model costs."""

from secrets import SystemRandom
from typing import Literal, Protocol

from pydantic import Field

from evaluation import Case, Observation, StrictModel

Population = Literal["random", "suspicious"]
ALLOWANCES = {"random": 800, "suspicious": 200}


class Sample(StrictModel):
    population: Population
    count: int = Field(strict=True, ge=1, le=100)


class Assessment(StrictModel):
    case_id: str
    reference_match: bool | None
    support_rank: int | None = Field(ge=1, le=5)
    reason: str
    cost_micros: Literal[0] = 0


class Judge(Protocol):
    version: str

    def assess(self, case: Case, obs: Observation) -> Assessment: ...


class LiteralJudge:
    version = "local/literal-v1"

    def assess(self, case: Case, obs: Observation) -> Assessment:
        """A literal quotation is evidence of overlap, not proof of factual correctness."""
        match = None
        rank = None
        if obs.answer:
            if case.reference_answer:
                match = case.reference_answer == obs.answer
            for i, item in enumerate((obs.ranked or [])[:5], 1):
                if item.excerpt and obs.answer in item.excerpt:
                    rank = i
                    break
        return Assessment(
            case_id=case.id,
            reference_match=match,
            support_rank=rank,
            reason="Verbatim answer in supplied excerpt"
            if rank
            else "Grounding unavailable; no verbatim evidence",
        )


def select_cases(
    rows: list[dict], observations: list[dict], sample: Sample
) -> list[str]:
    """Random sampling does not prefilter on score. Suspicious selection is reported separately."""
    answered = {o["case_id"] for o in observations if o.get("answer")}
    ids = [
        r["case_id"]
        for r in rows
        if r["case_id"] in answered
        and (
            sample.population == "random" or r["hit"] == 0 or r["exact_match"] is False
        )
    ]
    return SystemRandom().sample(ids, min(sample.count, len(ids)))


def assess_cases(data: dict, ids: list[str], judge: Judge) -> list[dict]:
    cases = {c["id"]: Case.model_validate(c) for c in data["cases"]}
    observations = {
        o["case_id"]: Observation.model_validate(o) for o in data["observations"]
    }
    return [judge.assess(cases[key], observations[key]).model_dump() for key in ids]
