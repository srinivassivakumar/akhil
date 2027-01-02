"""Hide project names and folder paths in AKHIL's window so it can be shown or recorded."""

from __future__ import annotations

import os
import re
from pathlib import Path

ENV_FLAG = "AKHIL_HIDE_PROJECTS"
MASK = "[hidden]"
MIN_NAME = 4  # shorter folder names would blank out ordinary words


def env_wants_hiding() -> bool:
    return os.environ.get(ENV_FLAG, "").strip().lower() in ("1", "true", "yes", "on")


def alias(position: int) -> str:
    """Stand-in label for the Nth project in the sidebar (1 based)."""
    return f"Project {position}"


def secrets_for(projects: list[Path]) -> list[str]:
    """Every string that identifies a project or this user, longest first so a path is hidden before its name."""
    found: set[str] = set()
    for project in projects:
        project = Path(project)
        for form in (str(project), project.as_posix(), str(project).replace("\\", "\\\\")):
            found.add(form)
        if len(project.name) >= MIN_NAME:
            found.add(project.name)
    home = Path.home()
    for form in (str(home), home.as_posix()):
        found.add(form)
    if len(home.name) >= MIN_NAME:
        found.add(home.name)
    return sorted((item for item in found if item), key=len, reverse=True)


def scrub(text: str, projects: list[Path]) -> str:
    """Replace project paths, project names and the user's home folder in text with a mask."""
    for secret in secrets_for(projects):
        text = re.sub(re.escape(secret), MASK, text, flags=re.IGNORECASE)
    return text
