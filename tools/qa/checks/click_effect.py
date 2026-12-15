"""A click or a changed selector must do something the user can see."""

from __future__ import annotations

try:
    from ..model import Finding
except ImportError:  # pragma: no cover
    from model import Finding


def check(snapshot: dict) -> list[Finding]:
    found: list[Finding] = []
    for click in snapshot.get("clicks", []):
        effect = (
            click.get("dom_changed") or click.get("requests") or click.get("navigated")
            or click.get("text_changed") or click.get("error_shown")
        )
        if not effect:
            found.append(Finding("CLICK_NO_EFFECT", f"clicking '{click.get('target', '?')}' changed nothing", where=str(click.get("target", ""))))
    for item in snapshot.get("selectors", []):
        if item.get("before") == item.get("after"):
            found.append(Finding("SELECTOR_STALE", f"changing '{item.get('control', '?')}' left the result the same", where=str(item.get("control", ""))))
    return found
