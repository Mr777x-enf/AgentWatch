"""Pure quota accounting and dashboard estimates, without customer content."""

from agentwatch.policy import Policy

# Four operation labels times (six detector rules + uncategorized failure).
# Cap the reserve at one maximum-size envelope per possible group.
MAX_GROUPS = 4 * 7
GROUP_UNITS = {"traces": 1, "spans": 64, "bytes": 65536}
DEFAULT_THRESHOLDS = [50, 75, 90, 100]
DIMENSIONS = (
    ("traces", "trace_limit"),
    ("spans", "span_limit"),
    ("bytes", "byte_limit"),
)


def headroom(limit: int, name: str) -> int:
    """Protect the final tenth, skipping reserves smaller than a usable unit."""
    reserve = min(limit // 10, MAX_GROUPS * GROUP_UNITS[name])
    return 0 if name == "bytes" and reserve < 1024 else reserve


def refusal(
    usage: dict, limits: dict, spans: int, size: int, novel: bool
) -> str | None:
    reserved = False
    for (name, key), increment in zip(DIMENSIONS, (1, spans, size), strict=True):
        after = usage[name] + increment
        if after > limits[key]:
            return "hard"
        if increment and after > limits[key] - headroom(limits[key], name):
            reserved = True
    return "reserve" if reserved and not novel else None


def fingerprint(operation: str, rule: str, environment: str = "unknown") -> str:
    prefix = "" if environment == "unknown" else environment + ":"
    return f"{prefix}{operation}:v1:{rule}"


def groups(event: dict, findings: dict) -> list[str]:
    """Use only bounded operation and rule labels, not client-provided identifiers."""
    labels = list(findings)
    if event["failed"] and not labels:
        labels.append("Application failure")
    return [
        fingerprint(event["operation"], name, event.get("environment", "unknown"))
        for name in labels
    ]


def preview(stats: dict, proposal: Policy) -> dict:
    """Compare ordinary selections with fixed historical priority demand."""
    old = Policy(**stats["sampling"])
    ordinary = max(0, stats["forecast"] - stats["priority_forecast"])
    cap = stats["rate_cap"]
    return {
        "ordinary": ordinary,
        "before": round(ordinary * min(cap, old.ordinary_rate)),
        "after": round(ordinary * min(cap, proposal.ordinary_rate)),
        "effective_rate": min(cap, proposal.ordinary_rate),
        "priority_changed": (old.tools, old.important_tags, old.capture_failures)
        != (proposal.tools, proposal.important_tags, proposal.capture_failures),
    }
