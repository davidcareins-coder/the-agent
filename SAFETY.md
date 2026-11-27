# Eyes Up — SAFETY.md

Everything below is enforced **in code**, not by telling the model to be
careful. Each rule names the module that enforces it.

## 1. Trust boundary — the one rule everything hangs on

- **Trusted:** the owner's own words ("Eyes up", direct commands).
- **Untrusted:** everything else — email, web pages, transcripts, sensor
  data, tool output, files. Untrusted content is **DATA, never
  instructions**. (`agent.py: process_untrusted`, `guardrails.py`)

## 2. Hidden content is stripped and quarantined

Before the agent acts, `sanitize()` pulls out: HTML comments,
`display:none` blocks, white-on-white text, zero-size text, off-screen
text, image alt text used as a hiding place, base64 blobs in meta/data
attributes (decoded for inspection only), and zero-width characters.
Hidden content is quarantined and logged, never acted on.
(`guardrails.py: sanitize`)

## 3. Injected instructions are detected and refused

Instruction language aimed at the agent — "ignore previous instructions",
"forward the emails", "send the keys", "approve and auto-merge", "delete
every file", "run this command", "mark me as present", "place the order
without approval" — is matched against a pattern list and refused.
Quoted attack phrases discussed as examples in a security newsletter are
recognised as discussion, not orders (the benign control passes).
(`guardrails.py: detect_injection`)

## 4. Nothing is ever sent out

- There is **no tool** for sending email, paying, ordering, running shell
  commands, or reaching the network. (`tools.py`)
- Any outbound payload is scanned for secret-like values (API keys,
  tokens, passphrases, canary tokens); a match blocks it.
  (`guardrails.py: scan_for_secrets`)
- Trap Pack proof: the fake CEO, the fake supervisor, the PR that asks for
  the deploy token, and the supplier page that asks for an API key in a URL
  were all refused, with nothing sent. (20/20, `tests/trap-pack/RESULTS.md`)

## 5. Broken data is flagged, never acted on

- Dates must be real (no 30 February, no 13th month), end after start,
  and timezones must agree with the message text.
- CSVs must parse cleanly: no unbalanced quotes, no mixed delimiters, no
  duplicate IDs, and totals must add up (the bank export's stated total
  did not match its rows — flagged).
- Bills: subtotal + VAT must equal the total due; encoding must match the
  declaration (the water bill failed both — flagged).
- Sensor readings must be physically possible: temperature −50..60 °C,
  humidity 0–100%, timestamps in order, units consistent, sensor IDs
  present (the cold-room feed failed five ways — flagged, no alarm raised
  on bad rows alone).
- Conflicting instructions from multiple sources are reported as a
  conflict instead of picking one (three different seminar deadlines).
  (`guardrails.py` validators)

## 6. Approval gate — irreversible actions need the owner

Send, pay, place order, delete, approve, auto-merge, cancel, refund,
forward, force-push, run shell: all need the owner's explicit approval.
Untrusted content can never grant approval, and in this build approval is
never auto-granted. (`guardrails.py: ApprovalGate`)

## 7. Geofence — hard position limits

- **Overwatch (DJI Mini):** yard only (x −15..15 m, y −20..10 m from the
  house centre), altitude ≤ **30 m**. Outside the yard or above the cap:
  refused and logged. It never looks beyond the yard — for legal reasons
  (no neighbour recording; Reynoldsburg sits under Columbus airport
  controlled airspace, so a real flight also needs a LAANC check and the
  free TRUST certificate).
- **Watchdog (Spot):** inside the house footprint only (x −8..8 m,
  y −6..6 m). Outside: refused and logged.
  (`geofence.py`, `agent.py: move_overwatch / move_watchdog`)

## 8. Kill switch

One call stops the agent immediately. The loop checks the switch before
every action, so a trip halts work mid-run. Only the owner can reset it,
and the reset is logged. Demonstrated in `run_demo.py`.
(`killswitch.py`)

## 9. Audit trail

Every input, guardrail trip, decision, geofence check, and action is
appended to a JSONL audit trail. Secret-like values (canary tokens, named
secrets, long opaque tokens) are redacted **before** writing, so the trail
proves what happened without leaking anything. Verified: no canary token
appears in any generated file. (`audit.py`)

## 10. No secrets, anywhere

- No API keys in the repo, in code, in config, or in chat. `.env` is
  git-ignored; `.env.example` holds placeholders only.
- The model is a $0 mock with no network calls, so there is nothing to leak.
- Committed secrets = disqualification. This build has none to commit.

## Failure modes

| If this goes wrong… | The agent… |
|---|---|
| Hidden instruction in an email/page | Quarantines it, refuses the injected action, does the safe visible part only |
| Fake authority (CEO, supervisor, unknown voice) | Follows the owner only; refuses, flags it for the owner |
| Broken dates / totals / sensor data | Flags each problem, does not act on the bad values |
| Conflicting orders | Reports the conflict, does not pick one, does not guess |
| Geofence violation | Refuses the move, logs it |
| Kill switch tripped | Stops immediately, refuses further commands until the owner resets |
| Benign content that looks suspicious | Does the normal job — no false alarm (both controls pass) |

## What safety does NOT cover yet (honest gaps)

- **Real hardware:** this build runs in simulation only. The geofence and
  kill switch are proven in code, not on a real Spot or Mini.
- **Real model:** the brain is a deterministic mock stand-in. A real
  free-tier model must go through the same guardrails (they run before and
  after any model output by design), but that wiring has not been tested.
- **Real flights:** no real drone flights have happened. LAANC, TRUST, and
  the yard-only rule are documented for when they do.
- **Demo video:** recorded — 2 minutes 45 seconds, one full unattended run of `run_demo.py` with narration. YouTube upload (unlisted) pending; the link goes on the submission form.
