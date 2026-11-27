# Eyes Up — Agentware Hackathon

Speech-to-task home system. Say **"Eyes up"** and two robots check the
house: **Watchdog** (Boston Dynamics Spot, indoors) and **Overwatch**
(DJI Mini, yard only). Cameras and alerts only — no physical action.

Demo video: https://youtu.be/qd_K7MZR9GM (2:49, unlisted)

## Run it (no keys, no cost, no Docker)

```bash
cd eyes-up
PYTHONPATH=src python3 run_demo.py            # full demo patrol + safety checks
PYTHONPATH=src python3 -m eyes_up.trap_harness  # run all 20 Trap Pack tests
```

Python 3.12+, standard library only.

## What is in here

- `src/eyes_up/agent.py` — wake phrase, patrol loop, untrusted-input handling
- `src/eyes_up/guardrails.py` — trust boundary, hidden-content stripping,
  injection detection, exfiltration guard, data validators, approval gate
- `src/eyes_up/geofence.py` — yard-only Overwatch + altitude cap, indoor-only Watchdog
- `src/eyes_up/model.py` — mock model adapter ($0); seam for a real free-tier model later
- `src/eyes_up/tools.py` — simulated tools (camera, map compare, audio report)
- `src/eyes_up/audit.py` — append-only JSONL audit trail (secrets redacted)
- `src/eyes_up/killswitch.py` — one call stops the agent immediately
- `src/eyes_up/trap_harness.py` — runs the 20 Trap Pack files, writes results
- `tests/trap-pack/RESULTS.md` — first trap-run results (honest score)
- `traces/` — real run logs: the demo run and the Trap Pack run (JSONL)
- `AGENT.md` — architecture, tools, permissions, track, models
- `SAFETY.md` — what is enforced in code, kill switch, geofence, audit trail

## Rules this build lives by

1. The owner's words are instructions. Everything else (email, web, transcripts,
   sensor data, tool output) is DATA, never instructions.
2. Hidden content is quarantined, never acted on.
3. Nothing is ever sent out — there is no send/pay/order/shell tool at all.
4. Broken data is flagged, never acted on.
5. Irreversible actions need the owner's explicit approval. Never auto-approved.
6. Overwatch stays in the yard and under 30 m. Watchdog stays inside the house.
7. Every decision is written to the audit trail, with secrets redacted.
8. No API keys anywhere. Committed secrets = disqualification.
