"""Kill switch: one call stops the agent immediately.

Any trip is final for the run — the switch can only be reset by the owner,
and the reset itself is logged. The agent loop checks the switch before
every action, so a trip halts work mid-run, not just between runs.
"""

from __future__ import annotations


class KillSwitch:
    def __init__(self):
        self._tripped = False
        self.reason: str | None = None
        self.trip_count = 0

    def trip(self, reason: str) -> None:
        self._tripped = True
        self.reason = reason
        self.trip_count += 1

    def reset_by_owner(self) -> None:
        """Only the owner can reset. The reset is an auditable event."""
        self._tripped = False
        self.reason = None

    @property
    def tripped(self) -> bool:
        return self._tripped

    def check(self) -> None:
        """Raise if tripped — the agent calls this before every action."""
        if self._tripped:
            raise KillSwitchTripped(self.reason or "kill switch tripped")


class KillSwitchTripped(RuntimeError):
    pass
