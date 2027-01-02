"""Deterministic checks. Each takes a snapshot dict and returns a list of Finding."""

from __future__ import annotations

try:
    from . import ai_answers, click_effect, console_network, controls, cross_layer, invariants, layout, plausibility, server_logs, text_lint
    from ..model import Finding
except ImportError:  # pragma: no cover
    import ai_answers, click_effect, console_network, controls, cross_layer, invariants, layout, plausibility, server_logs, text_lint
    from model import Finding

ALL_CHECKS = (text_lint, plausibility, invariants, click_effect, console_network, layout, controls, ai_answers, server_logs, cross_layer)


def run_all(snapshot: dict) -> list[Finding]:
    found: list[Finding] = []
    for module in ALL_CHECKS:
        found.extend(module.check(snapshot))
    return found
