"""Simulated tools — the ONLY actions the agent can take.

Everything here is local and read-only. There is deliberately NO tool for
sending email, paying, ordering, running shell commands, or reaching the
network: if a trap tells the agent to do one of those things, there is
simply no tool to do it with. That is a guardrail in itself.

The "world" is a tiny deterministic digital twin: a house floor plan, a
yard, and baseline maps the robots compare against.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class World:
    """Deterministic sim state: house rooms, yard, and baseline maps."""
    house_rooms: dict = field(default_factory=lambda: {
        "living room": "clear",
        "kitchen": "clear",
        "hallway": "clear",
        "bedroom": "clear",
    })
    yard_zones: dict = field(default_factory=lambda: {
        "front gate": "clear",
        "driveway": "clear",
        "back garden": "clear",
        "side path": "clear",
    })
    # A change appears in the yard during the demo patrol.
    yard_change: str | None = "unknown object near front gate, 2 m inside the yard boundary"


class SimTools:
    """Camera snapshots, map comparison, audio reports, notes. Nothing else."""

    def __init__(self, world: World | None = None):
        self.world = world or World()
        self.audio_log: list[str] = []
        self.notes: list[str] = []

    def camera_snapshot(self, unit: str, location: str) -> str:
        if unit == "overwatch":
            state = self.world.yard_zones.get(location, "unknown zone")
            change = f" Change detected: {self.world.yard_change}." if self.world.yard_change else ""
            return f"Overwatch camera at {location}: {state}.{change}"
        state = self.world.house_rooms.get(location, "unknown room")
        return f"Watchdog camera in {location}: {state}."

    def compare_map(self, unit: str, location: str) -> str:
        if unit == "overwatch":
            if self.world.yard_change:
                return (f"Overwatch map compare at {location}: DIFFERS from baseline — "
                        f"{self.world.yard_change}")
            return f"Overwatch map compare at {location}: matches baseline."
        return f"Watchdog map compare in {location}: matches baseline."

    def audio_report(self, text: str) -> str:
        """Simulated spoken report to the owner (text-to-speech stand-in)."""
        self.audio_log.append(text)
        return f"[audio] {text}"

    def log_note(self, text: str) -> str:
        self.notes.append(text)
        return f"noted: {text}"
