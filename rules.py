"""Deterministic findings, once per rule per trace."""


def diagnose(spans):
    findings = {}
    for s in spans:
        if s["name"] == "vector_search":
            if s.get("result_count") == 0:
                findings["Empty retrieval"] = (
                    "No documents returned. Check index coverage and filters; token validity is unknown."
                )
            if (
                s.get("requested")
                and s.get("indexed")
                and s["requested"] != s["indexed"]
            ):
                findings["Index mismatch"] = (
                    f"Requested {s['requested']}, indexed {s['indexed']}. Re-index the requested version without widening repository access."
                )
            if s.get("missing_file"):
                findings["Coverage gap"] = (
                    "File absent from chunks. Inspect selection and parsing before ranking."
                )
        if s["name"] == "generation" and s.get("ignored"):
            findings["Ignored evidence"] = (
                "Fixture reports a contradiction. Inspect context assembly and the generation prompt."
            )
        if s["name"] == "tool" and s.get("invalid"):
            findings["Invalid tool arguments"] = (
                "Validate tool parameters against its schema before execution."
            )
    stalled = [s for s in spans if s["name"] == "tool" and s.get("no_progress")]
    if len(stalled) >= 3:
        findings["Repeated tool calls"] = (
            f"{len(stalled)} stalled calls. Set a retry limit and stop when state is unchanged."
        )
    return findings
