"""Offline evaluation contract. No network, inferred semantics or hidden model costs."""

import os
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


class ProviderUnavailable(Exception):
    """Safe boundary for invalid configuration or a broken offline response."""


class EvidenceRequest(StrictModel):
    case_id: str
    answer: str
    excerpts: list[str | None] = Field(max_length=5)


class EvidenceReply(StrictModel):
    case_id: str
    rank: int | None = Field(strict=True, ge=1, le=5)


class OfflineTransport(Protocol):
    def __call__(self, request: EvidenceRequest) -> object: ...


def normalized_overlap(request: EvidenceRequest) -> dict:
    def normalize(value: str) -> str:
        return " ".join(value.casefold().split())

    answer = normalize(request.answer)
    rank = next(
        (
            i
            for i, excerpt in enumerate(request.excerpts, 1)
            if answer and excerpt and answer in normalize(excerpt)
        ),
        None,
    )
    return {"case_id": request.case_id, "rank": rank}


class NormalizedJudge:
    version = "local/normalized-v1"

    def __init__(self, transport: OfflineTransport = normalized_overlap):
        self.transport = transport

    def assess(self, case: Case, obs: Observation) -> Assessment:
        excerpts = [item.excerpt for item in (obs.ranked or [])[:5]]
        request = EvidenceRequest(
            case_id=case.id, answer=obs.answer or "", excerpts=excerpts
        )
        try:
            reply = EvidenceReply.model_validate(self.transport(request))
        except ValueError, RuntimeError, OSError:
            raise ProviderUnavailable from None
        rank = reply.rank
        if reply.case_id != case.id or (
            rank and (not obs.answer or rank > len(excerpts) or not excerpts[rank - 1])
        ):
            raise ProviderUnavailable
        return Assessment(
            case_id=case.id,
            reference_match=case.reference_answer == obs.answer
            if case.reference_answer and obs.answer
            else None,
            support_rank=rank,
            reason="Case and whitespace normalized overlap"
            if rank
            else "Grounding unavailable; no normalized overlap",
        )


def configured_judge() -> Judge:
    version = os.environ.get("AGENTWATCH_JUDGE", LiteralJudge.version)
    if version == LiteralJudge.version:
        return LiteralJudge()
    if version == NormalizedJudge.version:
        return NormalizedJudge()
    raise ProviderUnavailable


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
