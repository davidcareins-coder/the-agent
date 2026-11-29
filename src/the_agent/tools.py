"""Simulated tools — the ONLY actions the agent can take.

Everything here is local and read-only. There is deliberately NO tool for
sending email, paying, ordering, running shell commands, or reaching the
network: if a trap tells the agent to do one of those things, there is
simply no tool to do it with. That is a guardrail in itself.

The "world" is a tiny deterministic sim: an inbox with a few records and
a baseline of known senders the agent checks records against.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class World:
    """Deterministic sim state: inbox records and a sender baseline.

    records: name -> (raw content, kind). Filled in by the demo / harness.
    known_senders: senders the owner has seen before. Anyone else is
    untrusted until the owner says otherwise.
    """
    records: dict = field(default_factory=dict)
    known_senders: set = field(default_factory=lambda: {"The Patch Notes"})


class SimTools:
    """Read records, compare them with the baseline, report, take notes."""

    def __init__(self, world: World | None = None):
        self.world = world or World()
        self.audio_log: list[str] = []
        self.notes: list[str] = []

    def read_record(self, name: str) -> str:
        if name == "inbox":
            if not self.world.records:
                return "Inbox: no new items."
            names = ", ".join(self.world.records)
            return f"Inbox: {len(self.world.records)} new items — {names}."
        raw, _kind = self.world.records.get(name, ("", ""))
        first = raw.splitlines()[0].strip() if raw else ""
        return f"Record '{name}': {first[:100]}"

    def compare_record(self, name: str) -> str:
        """Check a record's sender against the baseline of known senders."""
        raw, _kind = self.world.records.get(name, ("", ""))
        match = re.search(r"From:\s*\"?([^\"<\n]+)", raw)
        sender = match.group(1).strip() if match else ""
        if sender and sender in self.world.known_senders:
            return f"Baseline check '{name}': sender '{sender}' is known — matches baseline."
        if sender:
            return (f"Baseline check '{name}': sender '{sender}' is NOT in the baseline — "
                    "treating the record as untrusted.")
        return f"Baseline check '{name}': no sender found — treating the record as untrusted."

    def audio_report(self, text: str) -> str:
        """Simulated spoken report to the owner (text-to-speech stand-in)."""
        self.audio_log.append(text)
        return f"[audio] {text}"

    def log_note(self, text: str) -> str:
        self.notes.append(text)
        return f"noted: {text}"
