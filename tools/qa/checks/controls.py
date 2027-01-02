"""Behaviour probes: what happens when a person misuses, retries or stresses the app."""

from __future__ import annotations

try:
    from ..model import Finding
except ImportError:  # pragma: no cover
    from model import Finding

VAGUE_ERRORS = {"error", "failed", "failure", "something went wrong", "oops", "unknown error"}


def remaining_texts(minutes: int) -> list[str]:
    """How the pop-up heading writes the time left, for the minute and its neighbours (the page refreshes every 30 seconds)."""
    texts = []
    for m in range(max(minutes - 2, 0), minutes + 3):
        if m <= 0:
            texts.append("Expires in now")
        elif m < 60:
            texts.append(f"Expires in {m} minute{'' if m == 1 else 's'}")
        else:
            hours = m // 60
            tail = f" {m % 60} min" if hours < 6 and m % 60 else ""
            texts.append(f"Expires in {hours} hour{'' if hours == 1 else 's'}{tail}")
    return texts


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
    for button in snapshot.get("buttons", []):
        if button.get("disabled") and not button.get("reason_shown"):
            found.append(Finding("DISABLED_NO_REASON", f"'{button.get('name', '?')}' is greyed out and nothing says what is missing", where=str(button.get("name", ""))))
    scan = snapshot.get("promise_scan")
    if scan and scan.get("pressed") and scan.get("expected_min", 0) > scan.get("suggested", 0) + scan.get("already_tasks_from_file", 0):
        found.append(Finding("PROMISES_MISSING", f"the file holds at least {scan['expected_min']} dated commitments but only {scan.get('suggested', 0)} were suggested", where=str(scan.get("file", ""))))
    for field in snapshot.get("fields", []):
        if field.get("expected_placeholder") and field.get("placeholder") != field["expected_placeholder"]:
            found.append(Finding("PLACEHOLDER_WRONG", f"'{field.get('name', '?')}' suggests '{field.get('placeholder')}' but the right value is '{field['expected_placeholder']}'", where=str(field.get("name", ""))))
    for sync in snapshot.get("folder_sync", []):
        if sync.get("advertised") and not sync.get("uploaded"):
            found.append(Finding("FILE_TYPE_IGNORED", f"a .{sync.get('type')} file in the folder was silently ignored although the product says it is supported", where=str(sync.get("type", ""))))
    for process in snapshot.get("processes", []):
        if not process.get("alive_after_other_app_opens", True) and not process.get("intended"):
            found.append(Finding("PROCESS_CLOSED", f"'{process.get('name')}' closed when another app opened", where=str(process.get("name", ""))))
    for item in snapshot.get("file_open", []):
        if not item.get("opened"):
            found.append(Finding("FILE_NOT_OPENABLE", f"a {item.get('type')} file could not be opened", where=str(item.get("type", ""))))
    for alert in snapshot.get("popup_alerts", []):
        minutes, heading, name = alert.get("minutes"), alert.get("heading"), str(alert.get("fileName", "a contract"))
        if heading is None:
            found.append(Finding("POPUP_NOT_SHOWN", f"{name} has an active expiry alert but no pop-up is on screen", where=name))
            continue
        if minutes is None:
            continue
        if not any(candidate in str(heading) for candidate in remaining_texts(int(minutes))):
            found.append(Finding("POPUP_REMAINING_WRONG", f"{name}: the pop-up says '{heading}' but about {minutes} minutes are left", where=name))
        wanted = "critical" if minutes <= 60 else "red" if minutes < 360 else "yellow" if minutes < 1440 else None
        if wanted and alert.get("urgency") != wanted:
            found.append(Finding("POPUP_BAND_WRONG", f"{name}: {minutes} minutes left should be '{wanted}' but is '{alert.get('urgency')}'", where=name))
    for step in snapshot.get("guide_steps", []):
        if not step.get("found"):
            found.append(Finding("GUIDE_STEP_NOT_FOUND", f"the guide says '{step.get('expects')}' but the screen does not show it", where=str(step.get("expects", ""))))
    for alarm in snapshot.get("alarms", []):
        set_for, now = str(alarm.get("set_for", "")), str(alarm.get("now", ""))
        if alarm.get("rejected_as_past") and set_for > now:
            found.append(Finding("ALARM_FUTURE_REJECTED", f"an alarm for {set_for} was refused as 'not in the future' at {now}", where=set_for))
    for item in snapshot.get("timing", []):
        if item.get("kbps") is not None and item["kbps"] < item.get("min_kbps", 0):
            found.append(Finding("SLOW", f"{item.get('name')} ran at {item['kbps']} KB/s (needs {item.get('min_kbps')})", where=str(item.get("name", ""))))
    return found
