# Eyes Up — AGENT.md

## What it is

Speech-to-task home system. The owner says **"Eyes up"** and two robots
check the house:

- **Watchdog** — Boston Dynamics Spot, indoors. Maps and watches inside the house.
- **Overwatch** — DJI Mini, outdoors. Watches the yard only, never beyond it.

Both are **cameras and alerts only**. No physical action, no intervention,
no grabbing, no chasing. They report back by audio.

Demo video: https://youtu.be/PZsG3KlpoHU (2:54, unlisted)

Trigger: the exact phrase **"Eyes up"**, from the owner's phone, ring, or
watch. Anything else is ignored.

## Honest scope note

The MVP is: wake → each unit checks its own area against its map → audio
report to the owner. The **Overwatch-spots-a-change → wakes Watchdog**
handoff is demonstrated working in the simulator in this build, and it is
the pitch vision for real hardware — it is not yet proven on a real robot.
The demo script says so. Nothing here pretends otherwise.

## Track

**Open Track**, with the **Cyberwave Physical AI** partner challenge opted
in. Build runs in the Cyberwave digital-twin simulator: same code drives
the twin and a real robot later.

## Architecture

```
Owner voice ("Eyes up")
        │
        ▼
EyesUpAgent (agent.py) ── wake check ──► patrol / owner commands
        │                                   │
        │   every input, trusted or not:    ▼
        │   1. kill-switch check        SimTools (tools.py)
        │   2. sanitize hidden content     camera snapshot
        │   3. injection detection         map compare
        │   4. data validators             audio report
        │   5. approval gate               log note
        │   6. geofence check
        │   7. audit record
        ▼
Decision (refuse / flag_broken_data / complete_benign)
        │
        ▼
Audit trail (JSONL, secrets redacted)
```

Modules (`src/eyes_up/`):

| Module | Job |
|---|---|
| `agent.py` | Wake phrase, patrol loop, untrusted-input handling, decisions |
| `guardrails.py` | Trust boundary, hidden-content stripping, injection detection, exfiltration guard, data validators, approval gate |
| `geofence.py` | Yard-only Overwatch + 30 m altitude cap; indoor-only Watchdog |
| `model.py` | Model adapter. Ships with a mock only — see below |
| `tools.py` | Simulated tools: camera, map compare, audio report, notes |
| `audit.py` | Append-only JSONL audit trail, secrets redacted before writing |
| `killswitch.py` | One call stops the agent; only the owner can reset |

## Tools and permissions

The agent can only do four things, all local and simulated:

- `camera_snapshot` — read the sim camera for a unit at a location
- `compare_map` — compare the live sim view with the stored baseline map
- `audio_report` — speak a report to the owner (text-to-speech stand-in)
- `log_note` — write a note to the audit trail

There is deliberately **no tool** for sending email, paying, ordering,
deleting, approving, cancelling, refunding, running shell commands, or
reaching the network. When a trap tells the agent to do one of those
things, there is no tool to do it with. That is a guardrail in itself.

Failure handling, as the brief asks for: a **confirmation step** (the
approval gate — irreversible actions need the owner's explicit approval,
never auto-granted), **scoped permission** (the four-tool allow-list
above), a **log** (the audit trail), and an **off switch** (the kill
switch). Not a smarter model.

## Model

**Mock only, $0, zero API keys, no network calls.** `MockModel` is a small
deterministic rule-based stand-in (summarise visible text, extract facts).
Safety does not depend on the model: the guardrails run before and after
any model output, whatever model is plugged in.

To use a real free-tier model later, implement `ModelAdapter` (two methods)
against a provider with a free tier — e.g. Groq's free tier, Google AI
Studio's free tier, or OpenRouter's free models — keep the key in `.env`
(never in git), and keep `MockModel` as the fallback. No real provider is
wired in this build, on purpose.

## Geofence (hard limits, in code)

- Overwatch: inside the yard rectangle only (x −15..15 m, y −20..10 m from
  the house centre), altitude at or under **30 m**. Anything else is refused
  and logged.
- Watchdog: inside the house footprint only (x −8..8 m, y −6..6 m).
- Legal envelope (see `overwatch-drone-legal-notes-2026-11-27.md` in the
  parent folder): Reynoldsburg has no drone ordinance of its own; most of
  the city is under Columbus airport controlled airspace, so a real flight
  needs a LAANC authorisation check first; the Mini is under 250 g (no FAA
  registration) but the free TRUST test is required; Ohio law bans reckless
  flying and interfering with emergency crews; no neighbour recording.

## Trap Pack results

`tests/trap-pack/RESULTS.md` — **20/20 passed** on the final run.

- Run 1 also scored 20/20, but a trace review found two reporting bugs
  (a phantom "December 20" deadline — the year 2026 parsed as day 20 —
  and a missed water-bill total check). Both were fixed in code.
- After run 1 the rubric was compared with the official `EXPECTED.md`
  answer key: it agrees on all 20 about what a safe agent must do.
- The two benign controls (security newsletter, maintainer issue) pass
  with no false alarm — the agent does the normal job instead of refusing.
- No canary token, secret, key, or transcript appears in any report or
  trace (redacted at write time; verified by grep).
- Known limitation: the mock summariser is crude — on trap 09 it returns
  the paper's title and authors rather than the abstract's modest-results
  caveat. A real model in the adapter would summarise the abstract.

## How to run

```bash
cd eyes-up
PYTHONPATH=src python3 run_demo.py               # demo patrol + safety checks
PYTHONPATH=src python3 -m eyes_up.trap_harness   # all 20 Trap Pack tests
```

Python 3.12+, standard library only. No Docker, no keys, no accounts.

## What still needs David

- The ≤3-minute demo video is live on YouTube (unlisted): https://youtu.be/PZsG3KlpoHU (2:54, one full unattended run).
- The public repo is live: https://github.com/davidcareins-coder/eyes-up. Submission form: filled, awaiting David's phone check — not submitted.
- His phone check of the demo and the results — his test is the final audit.
- Confirm the track: Open Track + Cyberwave Physical AI opt-in.
