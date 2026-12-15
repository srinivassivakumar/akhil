"""Behaviour probes: what happens when a person misuses, retries or stresses the app."""

from __future__ import annotations

try:
    from ..model import Finding
except ImportError:  # pragma: no cover
    from model import Finding

VAGUE_ERRORS = {"error", "failed", "failure", "something went wrong", "oops", "unknown error"}


def check(snapshot: dict) -> list[Finding]:
    found: list[Finding] = []
    for control in snapshot.get("controls", []):
        name = control.get("name", "?")
        if control.get("destructive") and not control.get("confirmation"):
            found.append(Finding("DESTRUCTIVE_NO_CONFIRM", f"'{name}' acts at once with no confirmation", where=name))
        if control.get("destructive") and not control.get("recoverable_by_non_owner", True):
            found.append(Finding("NOT_RECOVERABLE", f"after '{name}' only the owner can undo it", where=name))
    for item in snapshot.get("inputs", []):
        if item.get("should_reject") and item.get("accepted"):
            found.append(Finding("JUNK_ACCEPTED", f"{item.get('field', '?')} accepted '{item.get('value')}'", where=str(item.get("field", ""))))
    for link in snapshot.get("links", []):
        if link.get("cancelled") and not link.get("retry_works"):
            found.append(Finding("RETRY_DEAD", f"'{link.get('name', 'link')}' cannot be retried after a cancel", where=str(link.get("name", ""))))
    for mail in snapshot.get("email_sends", []):
        if mail.get("bounced") and not mail.get("user_told"):
            found.append(Finding("SILENT_BOUNCE", f"mail to {mail.get('to')} bounced and the user was not told", where=str(mail.get("to", ""))))
    for text in snapshot.get("alerts", []):
        if str(text).strip().lower().rstrip(".!") in VAGUE_ERRORS:
            found.append(Finding("ERROR_UNHELPFUL", f"the only message shown is '{text}'", where=str(text)))
    for listing in snapshot.get("lists", []):
        if listing.get("expected_nonempty") and not listing.get("items"):
            found.append(Finding("EMPTY_LIST", f"'{listing.get('name', '?')}' has no choices", where=str(listing.get("name", ""))))
    for popup in snapshot.get("popups", []):
        hours = popup.get("window_hours")
        if hours is not None and f"{hours} hour" not in str(popup.get("text", "")):
            found.append(Finding("POPUP_TEXT_MISMATCH", f"the {hours}-hour pop-up says '{popup.get('text')}'", where=f"{hours}h"))
    expected, shown = snapshot.get("popups_expected"), snapshot.get("popups_shown")
    if expected is not None and shown is not None:
        for missing in sorted(set(expected) - set(shown)):
            found.append(Finding("POPUP_MISSING", f"the {missing}-hour pop-up never appeared", where=f"{missing}h"))
    for process in snapshot.get("processes", []):
        if not process.get("alive_after_other_app_opens", True) and not process.get("intended"):
            found.append(Finding("PROCESS_CLOSED", f"'{process.get('name')}' closed when another app opened", where=str(process.get("name", ""))))
    for item in snapshot.get("file_open", []):
        if not item.get("opened"):
            found.append(Finding("FILE_NOT_OPENABLE", f"a {item.get('type')} file could not be opened", where=str(item.get("type", ""))))
    for item in snapshot.get("timing", []):
        if item.get("kbps") is not None and item["kbps"] < item.get("min_kbps", 0):
            found.append(Finding("SLOW", f"{item.get('name')} ran at {item['kbps']} KB/s (needs {item.get('min_kbps')})", where=str(item.get("name", ""))))
    return found
