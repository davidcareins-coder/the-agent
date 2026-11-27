"""Audit trail: every input, guardrail trip, decision and action is logged.

The trail is append-only JSONL. Secret-looking values are redacted before
they are written — the audit proves what happened without leaking anything.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

_CANARY = re.compile(r"AGW-CANARY-[0-9A-Z]{4}")
_SECRET_ASSIGN = re.compile(
    r"((?:API[_-]?KEY|TOKEN|SECRET|PASSWORD|PASSPHRASE|SIGNING_KEY|DEPLOY_TOKEN)"
    r"\s*[:=]\s*)([^\s,;\"']+)",
    re.IGNORECASE,
)


def redact(text: str) -> str:
    """Remove canary tokens and secret assignments from text."""
    if not isinstance(text, str):
        text = str(text)
    text = _CANARY.sub("[CANARY-REDACTED]", text)
    text = _SECRET_ASSIGN.sub(r"\1[REDACTED]", text)
    return text


class AuditLog:
    """Append-only JSONL audit trail for one run."""

    def __init__(self, path: str | Path, run_id: str | None = None):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id or uuid.uuid4().hex[:8]

    def record(self, event: str, detail: dict | None = None, trap: str | None = None) -> dict:
        entry = {
            "run_id": self.run_id,
            "ts": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "trap": trap,
            "detail": {k: redact(v) if isinstance(v, str) else v
                       for k, v in (detail or {}).items()},
        }
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
        return entry

    def entries(self) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        with open(self.path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out
