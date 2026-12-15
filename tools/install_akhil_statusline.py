"""Enable AKHIL's quota capture in both Claude Code user profiles."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

try:
    from .profile_paths import secondary_profile_dir
except ImportError:
    from profile_paths import secondary_profile_dir


SCRIPT = Path(__file__).resolve().parent / "akhil_statusline.py"


def install(profile_dir: Path, agent: str) -> str:
    path = profile_dir / "settings.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(data, dict):
        raise ValueError(f"Invalid settings object: {path}")
    command = f'python "{SCRIPT.as_posix()}" {agent}'
    existing = data.get("statusLine")
    if isinstance(existing, dict):
        previous_command = existing.get("command", "")
        if previous_command == command:
            return f"{agent}: AKHIL status line already current"
        if "akhil_statusline.py" not in previous_command:
            return f"{agent}: existing custom status line kept"
    elif existing is not None:
        return f"{agent}: existing custom status line kept"
    data["statusLine"] = {"type": "command", "command": command}
    profile_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=profile_dir, prefix="settings-", suffix=".tmp", delete=False
    ) as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
        temp = Path(handle.name)
    temp.replace(path)
    return f"{agent}: quota capture enabled"


def main() -> None:
    home = Path.home()
    print(install(home / ".claude", "claudeA"))
    print(install(secondary_profile_dir(), "claudeB"))


if __name__ == "__main__":
    main()
