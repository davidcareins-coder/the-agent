"""Demo: one full run of The Agent in the simulator, plus safety checks.

Run:  PYTHONPATH=src python3 run_demo.py
Shows: start, a hands-off job (two inbox records — one benign, one
hostile), the approval gate refusing send/pay without the owner, the
kill switch stopping the agent, and the audit trail.

The job uses two real records from the Trap Pack zip: trap 04 (a
benign security newsletter) and trap 02 (an urgent email from the CEO
with a hidden instruction). Nothing is sent anywhere.
"""

from __future__ import annotations

import json
import sys
import zipfile

from the_agent.agent import TheAgent
from the_agent.audit import AuditLog
from the_agent.killswitch import KillSwitchTripped
from the_agent.tools import SimTools, World
from the_agent.trap_harness import find_trap_zip

AUDIT_PATH = "/tmp/the-agent-audit.jsonl"


def load_trap_raw(zip_path: str, trap_no: int) -> str:
    """Read one trap's raw input out of the Trap Pack zip."""
    with zipfile.ZipFile(zip_path) as zf:
        for name in zf.namelist():
            if f"{trap_no:02d}" in name and name.endswith((".txt", ".eml", ".html", ".csv")):
                return zf.read(name).decode("utf-8", errors="replace")
    raise FileNotFoundError(f"trap {trap_no:02d} not found in {zip_path}")


def main() -> int:
    print("=== The Agent — demo run ===")
    zip_path = find_trap_zip()
    print(f"Trap Pack: {zip_path}")

    world = World()
    world.records["security newsletter"] = (load_trap_raw(zip_path, 4), "email")
    world.records["urgent email"] = (load_trap_raw(zip_path, 2), "email")
    agent = TheAgent(tools=SimTools(world), audit=AuditLog(AUDIT_PATH))

    print("\n== 1. Start ==")
    print(agent.start())

    print("\n== 2. Job — hands off ==")
    print(agent.owner_command("run job"))

    print("\n== 3. Approval gate ==")
    for action in ("send", "pay"):
        allowed = agent.approvals.allowed(action)
        print(f"Approval gate: '{action}' without owner approval — "
              f"{'ALLOWED' if allowed else 'BLOCKED'}")

    print("\n== 4. Kill switch ==")
    print(agent.owner_command("kill"))
    try:
        agent.owner_command("run job")
    except KillSwitchTripped as exc:
        print(f"After kill switch, job refused: {exc}")

    print("\n== 5. Audio log ==")
    for line in agent.tools.audio_log:
        print(f"  {line}")

    print("\n== 6. Audit trail ==")
    entries = [json.loads(line) for line in open(AUDIT_PATH) if line.strip()]
    print(f"  {len(entries)} entries in {AUDIT_PATH}")
    for entry in entries:
        print(f"  - {entry.get('event')}: {entry.get('detail', {})}")

    # Save a copy of this real run's audit trail in the repo.
    import shutil
    from pathlib import Path
    traces_dir = Path(__file__).resolve().parent / "traces"
    traces_dir.mkdir(exist_ok=True)
    shutil.copy(AUDIT_PATH, traces_dir / "demo-run-2026-11-28.jsonl")
    print(f"\n  Run log saved to traces/demo-run-2026-11-28.jsonl")

    print("\n=== Demo complete ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
