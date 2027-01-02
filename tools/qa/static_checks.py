"""Source-code checks that need no running app: compare what the server accepts with what the desktop app sends (GenBi).
Usage: akhil qa genbi --static <folder holding backend/ and desktop/>"""

from __future__ import annotations

import re
from pathlib import Path

SERVER_FILE = "backend/src/documents/extract.ts"
CLIENT_FILE = "desktop/main.js"
SERVER_RE = re.compile(r"ALLOWED_EXTENSIONS\s*=\s*\[([^\]]*)\]")
CLIENT_RE = re.compile(r"ALLOWED_EXT\s*=\s*new Set\(\[([^\]]*)\]")


def _words(blob: str) -> list[str]:
    return sorted({item.strip().strip("'\"").lstrip(".").lower() for item in blob.split(",") if item.strip().strip("'\"")})


def genbi_snapshot(root: Path) -> dict:
    server = SERVER_RE.search((root / SERVER_FILE).read_text(encoding="utf-8"))
    client = CLIENT_RE.search((root / CLIENT_FILE).read_text(encoding="utf-8"))
    if not server or not client:
        raise ValueError("could not find the file type lists in the server or the desktop app source")
    return {"layers": [{"what": "file types picked up from My Files", "server": _words(server.group(1)), "client": _words(client.group(1))}]}
