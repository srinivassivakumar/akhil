"""Locations for AKHIL's separate Claude Code profiles."""

from __future__ import annotations

import os
from pathlib import Path


def secondary_profile_dir(home: Path | None = None) -> Path:
    """Use an explicit profile path, or a neutral default for new installations."""
    if home is None:
        configured = os.environ.get("AKHIL_CLAUDE_B_CONFIG_DIR")
        if not configured and os.name == "nt":
            try:
                import winreg

                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                    configured, _ = winreg.QueryValueEx(key, "AKHIL_CLAUDE_B_CONFIG_DIR")
            except OSError:
                pass
        if configured:
            return Path(configured).expanduser().resolve()
        home = Path.home()
    return home / ".claude-akhil-secondary"
