"""Deterministic triage. Counts describe admitted traces, never all application traffic."""

from typing import Literal

Status = Literal[
    "Open",
    "Investigating",
    "Acknowledged",
    "Fix proposed",
    "Testing",
    "Resolved",
    "Reopened",
    "Ignored",
]

# Hypotheses, checks, suggested change, risk, impact and rough implementation effort.
GUIDES = {
    "Empty retrieval": (
        "Missing index, over-restrictive filters or ranking error.",
        "Verify requested commit, expected file and indexed chunks. Replay with identical repository and commit filters; inspect permitted generation context.",
        "Return search unavailable when evidence is absent. Do not infer token expiry.",
        "Over-broad fallback could expose another repository.",
        "Reduce unsupported answers.",
        "Small",
    ),
    "Index mismatch": (
        "The index worker may be behind or pointing at a stale checkpoint.",
        "Compare the requested revision with the index manifest. Verify a known file and a foreign-repository denial.",
        "Index the requested commit and return unavailable until it is ready. Keep repository and commit boundaries.",
        "Re-indexing may increase storage and compute.",
        "Restore version-specific search.",
        "Medium",
    ),
    "Coverage gap": (
        "An exclusion rule or parser may have skipped the source.",
        "Check the Git tree, file allowlist, parser logs and indexed chunk IDs.",
        "Correct the file selector or parser and re-index only the permitted revision.",
        "Do not ingest excluded secrets.",
        "Restore missing source coverage.",
        "Medium",
    ),
    "Ignored evidence": (
        "Context assembly may have dropped evidence, or generation may have ignored it.",
        "Compare retrieved evidence with permitted final context and test a known answer.",
        "Preserve relevant excerpts and require an explicit abstention when support is missing.",
        "Additional context can increase token usage.",
        "Reduce unsupported claims.",
        "Medium",
    ),
    "Invalid tool arguments": (
        "Caller schema and tool contract may differ.",
        "Replay valid, missing-field and wrong-type fixtures before side effects.",
        "Validate arguments against the tool schema before dispatch.",
        "Strict validation may reject legacy payloads.",
        "Prevent invalid executions.",
        "Small",
    ),
    "Repeated tool calls": (
        "A retry path may not detect unchanged state.",
        "Replay a stalled tool and a progressing sequence, checking retry counts and cost.",
        "Limit retries and stop when state does not advance.",
        "A limit that is too low can interrupt recovery.",
        "Bound unnecessary calls.",
        "Small",
    ),
    "Application failure": (
        "An unhandled application or dependency error may have escaped.",
        "Inspect permitted error metadata and reproduce with the same release and operation.",
        "Handle the verified failure at its boundary and retain a regression test.",
        "Do not suppress unrelated errors.",
        "Reduce uncaught failures.",
        "Unknown",
    ),
}


def severity(rule: str, count: int) -> str:
    if rule == "Application failure":
        return "Critical" if count >= 10 else "High"
    if (
        rule in ("Index mismatch", "Repeated tool calls", "Ignored evidence")
        or count >= 10
    ):
        return "High"
    if rule == "Empty retrieval" and count == 1:
        return "Low"
    return "Medium" if rule in GUIDES else "Informational"


def evidence(rule: str, spans: list[dict]) -> dict:
    """Keep observations from the triggering spans distinct from inferred explanations."""
    facts = []
    verified = []
    stalled = [s for s in spans if s["name"] == "tool" and s.get("no_progress")]
    if rule == "Application failure":
        facts.append("An application exception escaped the trace.")
    if rule == "Repeated tool calls":
        facts.append(f"{len(stalled)} tool calls marked no progress.")
    for s in spans:
        if s["name"] == "vector_search":
            if rule == "Empty retrieval" and s.get("result_count") == 0:
                facts.append("Vector search returned zero results.")
            if rule == "Coverage gap" and s.get("missing_file"):
                facts.append("Instrumentation flagged a missing indexed file.")
            if (
                rule in ("Empty retrieval", "Index mismatch")
                and s.get("requested")
                and s.get("indexed")
                and s["requested"] != s["indexed"]
                and (rule != "Empty retrieval" or s.get("result_count") == 0)
            ):
                verified.append(
                    f"Revision mismatch: requested {s['requested']}, indexed {s['indexed']}."
                )
        if (
            rule == "Invalid tool arguments"
            and s["name"] == "tool"
            and s.get("invalid")
        ):
            facts.append("Tool span marked invalid arguments.")
        if (
            rule == "Ignored evidence"
            and s["name"] == "generation"
            and s.get("ignored")
        ):
            facts.append("Generation span flagged ignored evidence.")
    if rule == "Index mismatch":
        facts.extend(verified)
    cost = None
    if (
        rule == "Repeated tool calls"
        and len(stalled) > 1
        and all("cost_micros" in s for s in stalled[1:])
    ):
        cost = sum(s["cost_micros"] for s in stalled[1:])
    return {
        "facts": list(dict.fromkeys(facts)),
        "verified": list(dict.fromkeys(verified)),
        "retry_micros": cost,
    }


def advice(rule: str, spans: list[dict]) -> dict:
    hypothesis, test, fix, risk, impact, effort = GUIDES[rule]
    detail = evidence(rule, spans)
    if rule == "Empty retrieval" and detail["verified"]:
        fix = GUIDES["Index mismatch"][2]
    return {
        **detail,
        "hypothesis": hypothesis,
        "test": test,
        "fix": fix,
        "risk": risk,
        "impact": impact,
        "effort": effort,
        "missing": "Affected files and root cause are not established. Token validity is unknown."
        if rule in ("Empty retrieval", "Index mismatch")
        else "Affected files and underlying cause are not established.",
    }


def comparison(rows: list[dict]) -> dict:
    """Compare the latest two numbered releases. Unknown versions are not baselines."""
    numbered = sorted(
        (r for r in rows if r["release"] != "unknown"),
        key=lambda r: tuple(map(int, r["release"][1:].split("."))),
    )
    if len(numbered) < 2:
        return {"signal": "Insufficient release history"}
    before, after = numbered[-2:]
    change = (
        after["affected"] / after["admitted"] - before["affected"] / before["admitted"]
    )
    if min(before["admitted"], after["admitted"]) < 5:
        signal = "Small sample — inconclusive"
    elif change >= 0.1 - 1e-12 and after["affected"] >= 2:
        signal = "Possible regression"
    elif change < 0:
        signal = "Lower observed share"
    else:
        signal = "No regression signal"
    return {
        "baseline": before["release"],
        "candidate": after["release"],
        "delta_pp": round(100 * change, 2),
        "signal": signal,
    }
