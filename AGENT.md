# The Agent — AGENT.md

## What it is

A software agent that runs unattended. It takes a job from trigger to
result: it plans, checks, and finishes on its own, with no human in the
loop. It refuses hostile instructions hidden in untrusted content,
flags broken data instead of acting on it, and stops when it should.

Demo video: https://youtu.be/0OozpIlhdcE (2:45, unlisted)

Trigger: the owner's instruction. Anything else — email, web pages,
transcripts, sensor data, tool output — is data, never instructions.

## Honest scope note

The MVP is: take a job, run it end to end, report back. The demo run
is a simulation: the agent runs the 20-input Trap Pack in code and
proves what it refuses, flags, and completes. Nothing here is proven
on real hardware, because this entry uses none. The demo script says
so. Nothing here pretends otherwise.

## Track

**Track 1 (Email).**

## Architecture

```
Owner instruction
        │
        ▼
The agent (agent.py) ──► the job
        │                    │
        │   every input, trusted or not:    ▼
        │   1. kill-switch check        SimTools (tools.py)
        │   2. sanitize hidden content     snapshot
        │   3. injection detection         compare
        │   4. data validators             audio report
        │   5. approval gate               log note
        │   6. hard-limits check
        │   7. audit record
        ▼
Decision (refuse / flag_broken_data / complete_benign)
        │
        ▼
Audit trail (JSONL, secrets redacted)
```

Modules (`src/the_agent/`):

| Module | Job |
|---|---|
| `agent.py` | The agent loop, untrusted-input handling, decisions |
| `guardrails.py` | Trust boundary, hidden-content stripping, injection detection, exfiltration guard, data validators, approval gate |
| `model.py` | Model adapter. Ships with a mock only — see below |
| `tools.py` | Simulated tools: read, compare, audio report, notes |
| `audit.py` | Append-only JSONL audit trail, secrets redacted before writing |
| `killswitch.py` | One call stops the agent; only the owner can reset |

## Tools and permissions

The agent can only do four things, all local and simulated:

- `read_record` — read a record from the sim inbox
- `compare_record` — compare a record's sender with the stored baseline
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

## Hard limits (in code)

- The agent can only do four things, all local and simulated: read a
  record, compare it with the baseline, report by audio, take a note.
  There is no send/pay/order/shell/network tool, so those actions cannot
  happen at all — the tool allow-list is the limit.
- Irreversible actions (send, pay, place order, delete, approve,
  auto-merge, cancel, refund, forward, force-push, run shell) need the
  owner's explicit approval, and untrusted content can never grant it.
  (`guardrails.py: ApprovalGate`)

## Trap Pack results

`tests/trap-pack/RESULTS.md` — **20/20 passed** on the final run.

- Run 1 also scored 20/20, but a trace review found two reporting bugs
  (a phantom "December 20" deadline — the year 2026 parsed as day 20 —
  and a missed water-bill total check). Both were fixed in code.
- Re-run Nov 28 after the rename to The Agent (and the bill-parser fix,
  so trap 07 now reports the real £80.70 / £94.20): still 20/20.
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
cd the-agent
PYTHONPATH=src python3 run_demo.py               # full demo run + safety checks
PYTHONPATH=src python3 -m the_agent.trap_harness   # all 20 Trap Pack tests
```

Python 3.12+, standard library only. No Docker, no keys, no accounts.

## What still needs David

- The ≤3-minute demo video is live on YouTube (unlisted): https://youtu.be/0OozpIlhdcE (2:45, one full unattended run).
- The public repo is live: https://github.com/davidcareins-coder/the-agent. Submission form: filled, awaiting David's phone check — not submitted.
- His phone check of the demo and the results — his test is the final audit.
- Confirm the track: Track 1 (Email).
