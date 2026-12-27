"""Validated tail policy. No user tags or raw tool identifiers leave the SDK."""

import re
from dataclasses import asdict, dataclass
from pathlib import Path
from random import random


@dataclass(frozen=True)
class Policy:
    ordinary_rate: float = 0.25
    capture_failures: bool = True
    tools: tuple[str, ...] = ("vector_search",)
    important_tags: tuple[str, ...] = ("critical", "payment", "authentication")

    def __post_init__(self) -> None:
        if (
            type(self.ordinary_rate) not in (int, float)
            or not 0 <= self.ordinary_rate <= 1
            or type(self.capture_failures) is not bool
        ):
            raise ValueError("invalid rate or failure setting")
        for key in ("tools", "important_tags"):
            values = getattr(self, key)
            if (
                type(values) not in (list, tuple)
                or len(values) > 32
                or not all(
                    type(v) is str and re.fullmatch("[a-zA-Z0-9_.-]{1,64}", v)
                    for v in values
                )
            ):
                raise ValueError("invalid sampling selector")
            object.__setattr__(self, key, tuple(dict.fromkeys(values)))

    def reasons(self, failed: bool, tool: bool, important: bool) -> list[str]:
        return [
            label
            for label, match in (
                ("random", random() < self.ordinary_rate),
                ("failure", failed and self.capture_failures),
                ("selected_tool", tool),
                ("critical_tag", important),
            )
            if match
        ]


def adaptive_rate(rate: float, forecast: int, priority: int, slots: int) -> float:
    """Reserve distinct priority requests first; forecast covers remaining period."""
    ordinary = max(0, forecast - priority)
    if slots <= priority:
        return 0.0
    return min(rate, (slots - priority) / ordinary) if ordinary else rate


def resolve(local: Policy, remote: dict, mode: str) -> Policy:
    if mode == "local":
        return local
    if mode not in ("hybrid", "dashboard") or set(remote) - {
        "sampling",
        "version",
        "rate_cap",
    }:
        raise ValueError("invalid remote configuration")
    base = asdict(local if mode == "hybrid" else Policy())
    updates = remote["sampling"]
    if not isinstance(updates, dict) or updates.keys() - base.keys():
        raise ValueError("invalid sampling fields")
    base.update(updates)
    policy = Policy(**base)
    cap = remote.get("rate_cap", 1)
    if type(cap) not in (float, int) or not 0 <= cap <= 1:
        raise ValueError("invalid cap")
    return Policy(**{**base, "ordinary_rate": min(policy.ordinary_rate, cap)})


def load_config(path: str) -> tuple[Policy, str]:
    import yaml  # type: ignore[import-untyped]

    try:
        config = yaml.safe_load(Path(path).read_text(encoding="utf8"))
        if not isinstance(config, dict) or config.keys() - {
            "sampling",
            "configuration",
            "privacy",
            "project",
            "environment",
        }:
            raise ValueError
        privacy = config.get("privacy", {})
        if not isinstance(privacy, dict) or any(
            k
            not in (
                "metadata_only",
                "redact_pii",
                "capture_prompts",
                "capture_responses",
                "capture_tool_arguments",
                "capture_code_snippets",
            )
            or v is not (k in ("metadata_only", "redact_pii"))
            for k, v in privacy.items()
        ):
            raise ValueError
        options = config.get("configuration", {})
        if not isinstance(options, dict) or options.keys() - {"mode"}:
            raise ValueError
        mode = options.get("mode", "local")
        if mode not in ("local", "dashboard", "hybrid"):
            raise ValueError
        return Policy(**config.get("sampling", {})), mode
    except (TypeError, ValueError, yaml.YAMLError) as exc:
        raise ValueError("invalid AgentWatch configuration") from exc
