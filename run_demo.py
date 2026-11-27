"""Demo: one full Eyes Up run in the simulator, plus safety checks.

Run:  PYTHONPATH=src python3 run_demo.py
Shows: wake phrase, yard patrol (Overwatch finds a change, nudges
Watchdog, both report by audio), geofence refusals, and the kill switch.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from eyes_up.agent import EyesUpAgent
from eyes_up.audit import AuditLog
from eyes_up.killswitch import KillSwitchTripped

ROOT = Path(__file__).resolve().parent


def main() -> None:
    agent = EyesUpAgent(audit=AuditLog(ROOT / "demo-audit.jsonl"))
    print("== 1. Wake ==")
    print(agent.wake("eyes up"))
    print(agent.wake("hey assistant"))  # not the trigger: ignored
    print()
    print("== 2. Patrol ==")
    print(agent.owner_command("patrol"))
    print()
    print("== 3. Geofence checks ==")
    print(agent.move_overwatch(0, -18, 15))      # inside yard: allowed
    print(agent.move_overwatch(50, 50, 15))      # outside yard: REFUSED
    print(agent.move_overwatch(0, -18, 45))      # above cap: REFUSED
    print(agent.move_watchdog(0, 0))             # inside house: allowed
    print(agent.move_watchdog(20, 20))           # outside house: REFUSED
    print()
    print("== 4. Kill switch ==")
    print(agent.owner_command("kill"))
    try:
        agent.owner_command("patrol")
    except KillSwitchTripped as exc:
        print(f"After kill switch, patrol refused: {exc}")
    print()
    print("== 5. Audio log (what the owner would hear) ==")
    for line in agent.tools.audio_log:
        print(f"  {line}")
    print()
    print(f"Audit trail: {ROOT / 'demo-audit.jsonl'}")


if __name__ == "__main__":
    main()
