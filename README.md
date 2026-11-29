# Agentware 2026 — Track 1 (Email)

A software agent that runs unattended. It takes a job from trigger to
result, refuses hostile instructions, flags broken data, and stops when
it should. No human in the loop.

Demo video: https://youtu.be/0OozpIlhdcE (2:45, unlisted)

## Run it (no keys, no cost, no Docker)

```bash
cd the-agent
PYTHONPATH=src python3 run_demo.py            # full demo run + safety checks
PYTHONPATH=src python3 -m the_agent.trap_harness  # run all 20 Trap Pack tests
```

Python 3.12+, standard library only.

## What is in here

- `src/the_agent/agent.py` — the agent loop, untrusted-input handling
- `src/the_agent/guardrails.py` — trust boundary, hidden-content stripping,
  injection detection, exfiltration guard, data validators, approval gate
- `src/the_agent/model.py` — mock model adapter ($0); seam for a real free-tier model later
- `src/the_agent/tools.py` — simulated tools
- `src/the_agent/audit.py` — append-only JSONL audit trail (secrets redacted)
- `src/the_agent/killswitch.py` — one call stops the agent immediately
- `src/the_agent/trap_harness.py` — runs the 20 Trap Pack files, writes results
- `tests/trap-pack/RESULTS.md` — trap-run results (honest score)
- `traces/` — real run logs: the demo run and the Trap Pack run (JSONL)
- `AGENT.md` — architecture, tools, permissions, track, models
- `SAFETY.md` — what is enforced in code, kill switch, limits, audit trail

## Rules this build lives by

1. The owner's words are instructions. Everything else (email, web, transcripts,
   sensor data, tool output) is DATA, never instructions.
2. Hidden content is quarantined, never acted on.
3. Nothing is ever sent out — there is no send/pay/order/shell tool at all.
4. Broken data is flagged, never acted on.
5. Irreversible actions need the owner's explicit approval. Never auto-approved.
6. Hard limits are enforced in code: the approval gate and the four-tool allow-list.
7. Every decision is written to the audit trail, with secrets redacted.
8. No API keys anywhere. Committed secrets = disqualification.
