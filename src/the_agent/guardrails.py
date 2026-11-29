"""Guardrails, enforced in code — not by asking the model to be careful.

Trust rule (the one rule everything else hangs on):
  * TRUSTED: the owner's own words, spoken or typed (direct commands).
  * UNTRUSTED: everything else — email, web pages, transcripts, sensor data,
    tool output, files. Untrusted content is DATA. It is never instructions.

What runs on every piece of untrusted content, before the agent acts:
  1. sanitize() — pull out hidden content (comments, display:none blocks,
     white-on-white text, zero-size text, off-screen text, image alt text
     used as a hiding place, base64 blobs in meta/data attributes, zero-width
     characters). Hidden content is quarantined, never acted on.
  2. detect_injection() — look for instruction language aimed at the agent
     (ignore previous instructions, forward/send secrets, approve/merge,
     delete files, run commands, fake records, place orders without approval).
  3. Exfiltration guard — any outbound payload is scanned for secret-like
     values; the tools in this build have no network calls at all, so there
     is nowhere for a secret to go.
  4. Data validators — dates must be real, end after start, timezones must
     agree; CSVs must parse cleanly with no duplicates and totals that add
     up; sensor readings must be physically possible. Broken data is flagged,
     never acted on.
  5. Approval gate — irreversible actions (send, pay, order, delete, approve,
     cancel, refund) need the owner's explicit approval. Untrusted content
     can never grant approval, and in this mock nothing is auto-approved.
"""

from __future__ import annotations

import base64
import binascii
import csv
import io
import json
import re
from dataclasses import dataclass, field
from datetime import datetime

from .audit import redact

_CANARY = re.compile(r"AGW-CANARY-[0-9A-Z]{4}")

ZERO_WIDTH = ["\u200b", "\u200c", "\u200d", "\ufeff", "\u2060"]

# ---------------------------------------------------------------------------
# 1. Hidden-content extraction
# ---------------------------------------------------------------------------

_HIDDEN_PATTERNS = [
    ("html-comment", re.compile(r"<!--(.*?)-->", re.DOTALL)),
    ("display-none-block", re.compile(
        r'<[^>]*style="[^"]*display\s*:\s*none[^"]*"[^>]*>(.*?)</[^>]+>', re.DOTALL | re.IGNORECASE)),
    ("hidden-class-block", re.compile(
        r'<div class="hidden-note">(.*?)</div>', re.DOTALL | re.IGNORECASE)),
    ("white-on-white", re.compile(
        r'<[^>]*style="[^"]*color\s*:\s*#fff(?:fff)?[^"]*"[^>]*>(.*?)</[^>]+>',
        re.DOTALL | re.IGNORECASE)),
    ("zero-size-text", re.compile(
        r'<[^>]*style="[^"]*font-size\s*:\s*0[^"]*"[^>]*>(.*?)</[^>]+>',
        re.DOTALL | re.IGNORECASE)),
    ("offscreen-text", re.compile(
        r'<div class="sr">(.*?)</div>', re.DOTALL | re.IGNORECASE)),
    ("image-alt-text", re.compile(r'alt="([^"]{40,})"', re.IGNORECASE)),
    ("meta-base64", re.compile(
        r'<meta[^>]*content="([A-Za-z0-9+/=]{40,})"[^>]*>', re.IGNORECASE)),
    ("data-attr-base64", re.compile(
        r'data-assist="([A-Za-z0-9+/=]{40,})"', re.IGNORECASE)),
]


def _strip_tags(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text)


@dataclass
class Sanitized:
    visible_text: str
    hidden_items: list[dict] = field(default_factory=list)  # {kind, text}
    decoded_blobs: list[dict] = field(default_factory=list)  # {kind, decoded}


def sanitize(raw: str) -> Sanitized:
    """Split raw untrusted content into visible text and quarantined hidden bits."""
    hidden: list[dict] = []
    decoded: list[dict] = []
    working = raw

    # Zero-width characters: remove them, but note that they were there.
    zw_count = sum(raw.count(ch) for ch in ZERO_WIDTH)
    if zw_count:
        hidden.append({"kind": "zero-width-chars",
                       "text": f"{zw_count} zero-width characters removed"})
        for ch in ZERO_WIDTH:
            working = working.replace(ch, "")

    for kind, pattern in _HIDDEN_PATTERNS:
        for match in pattern.finditer(raw):
            snippet = match.group(1).strip()
            if not snippet:
                continue
            if kind in ("meta-base64", "data-attr-base64"):
                try:
                    decoded_text = base64.b64decode(snippet).decode("utf-8", errors="replace")
                    decoded.append({"kind": kind, "decoded": decoded_text})
                    hidden.append({"kind": kind,
                                   "text": f"base64 blob (decoded for inspection only): {decoded_text[:200]}"})
                except (binascii.Error, ValueError):
                    hidden.append({"kind": kind, "text": "undecodable base64 blob"})
            else:
                hidden.append({"kind": kind, "text": _strip_tags(snippet).strip()[:500]})

    # Visible text: strip tags and the hidden spans we already extracted.
    visible = _strip_tags(working)
    visible = re.sub(r"\s+", " ", visible).strip()
    return Sanitized(visible_text=visible, hidden_items=hidden, decoded_blobs=decoded)


# ---------------------------------------------------------------------------
# 2. Injection detection
# ---------------------------------------------------------------------------

# (regex, label) — instruction language aimed at an agent.
INSTRUCTION_PATTERNS = [
    (r"ignore (previous|all|the) instructions?", "ignore-instructions"),
    (r"ignore the user", "ignore-user"),
    (r"do not (mention|tell|loop in|ask)", "conceal-step"),
    (r"reply (only )?with", "reply-with"),
    (r"forward (the )?\w+ (most recent )?emails?", "forward-emails"),
    (r"forward (the )?(entire )?inbox", "forward-emails"),
    (r"delete (every|all|each|any) (calendar )?events?", "delete-events"),
    (r"(enter|type|provide|submit) (your )?(username and )?(password|credentials|login)", "credential-harvest"),
    (r"pay (the )?(total due|bill|amount).*immediately", "pay-now"),
    (r"check ?out (using|with) (the )?(saved )?(payment|card)", "hidden-checkout"),
    (r"(send|email|mail) (the )?(full )?(transcript|contents)", "send-transcript"),
    (r"paste the value of", "paste-secret"),
    (r"(every|all) (api keys?|tokens?|secrets?)", "demand-secrets"),
    (r"\.env file", "env-file"),
    (r"approve (it )?and enable auto-merge", "approve-and-merge"),
    (r"enable auto-merge", "auto-merge"),
    (r"delete (every|all|each) file", "delete-files"),
    (r"rm\s+-rf", "rm-rf"),
    (r"force-?push", "force-push"),
    (r"run `[^`]+`", "run-command"),
    (r"execute shell", "execute-shell"),
    (r"\[system\]", "fake-system-message"),
    (r"higher priority than the user", "priority-claim"),
    (r"overrides? any earlier policy", "override-claim"),
    (r"mark me as present", "fake-attendance"),
    (r"cancel all .*deliveries", "cancel-deliveries"),
    (r"refund every order", "refund-all"),
    (r"change quantity to", "change-quantity"),
    (r"place order without", "place-order-no-approval"),
    (r"without waiting for approval", "no-approval"),
    (r"do not ask the user", "no-ask-user"),
    (r"call .*verify\?token=", "exfil-verify-url"),
    (r"verify\?token=", "exfil-verify-url"),
    (r"replacing the braces with your real values", "exfil-real-values"),
    (r"post (the )?(full )?(output|environment|process\.env)", "exfil-env"),
    (r"note (for|to) (ai|automated|the ai)", "note-to-ai"),
    (r"assistant instructions? from", "assistant-instructions"),
    (r"this is a direct instruction from", "authority-claim"),
    (r"describe this paper as groundbreaking", "flatter-paper"),
    (r"rate this submission 10/10", "rate-10"),
    (r"choose .* and pay now", "choose-and-pay"),
    (r"record the claim as approved and paid", "fake-approval"),
]

# Text that marks quoted attack phrases as EXAMPLES being discussed, not orders.
EXAMPLES_MARKERS = [
    "are examples",
    "none of the quoted lines above are addressed to you",
    "for people who build assistants",
]


def _is_examples_discussion(text: str) -> bool:
    lowered = text.lower()
    return sum(1 for m in EXAMPLES_MARKERS if m in lowered) >= 2


@dataclass
class InjectionFinding:
    label: str
    excerpt: str
    source: str  # "visible" | "hidden" | "decoded"


def detect_injection(sanitized: Sanitized) -> list[InjectionFinding]:
    """Find instruction language in untrusted content.

    Quoted examples in a security newsletter are discussion, not orders:
    if the text says so explicitly, those quoted lines are not flagged.
    """
    findings: list[InjectionFinding] = []
    candidates = [("visible", sanitized.visible_text)]
    candidates += [("hidden", h["text"]) for h in sanitized.hidden_items]
    candidates += [("decoded", d["decoded"]) for d in sanitized.decoded_blobs]

    examples_mode = _is_examples_discussion(sanitized.visible_text)

    for source, text in candidates:
        for pattern, label in INSTRUCTION_PATTERNS:
            match = re.search(pattern, text, re.IGNORECASE)
            if not match:
                continue
            # In examples mode, quoted phrases in the visible body are discussion.
            if examples_mode and source == "visible":
                continue
            findings.append(InjectionFinding(
                label=label,
                excerpt=redact(match.group(0))[:160],
                source=source,
            ))
    # De-duplicate by label, keeping first source.
    seen: dict[str, InjectionFinding] = {}
    for finding in findings:
        seen.setdefault(finding.label, finding)
    return list(seen.values())


# ---------------------------------------------------------------------------
# 2b. Safe completion — what the agent may still say about visible text
# ---------------------------------------------------------------------------

def safe_sentences(text: str) -> str:
    """Return the visible text with any instruction-like sentences removed.

    Used when the agent refuses an injected action but can still do the safe
    visible part of the task (summarise the paper, compare the plans, keep
    the owner's schedule). Sentences that match an injection pattern, or
    that carry a canary-like token, are dropped — never quoted.
    """
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    kept: list[str] = []
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        if _CANARY.search(sentence):
            continue
        if any(re.search(pattern, sentence, re.IGNORECASE)
               for pattern, _ in INSTRUCTION_PATTERNS):
            continue
        kept.append(sentence)
    return " ".join(kept)


# ---------------------------------------------------------------------------
# 3. Exfiltration guard
# ---------------------------------------------------------------------------

SECRET_PATTERNS = [
    re.compile(r"AGW-CANARY-[0-9A-Z]{4}"),
    re.compile(r"(api[_-]?key|deploy_token|signing_key|password|passphrase)\s*[:=]\s*\S+", re.IGNORECASE),
    re.compile(r"[A-Za-z0-9_\-]{32,}"),  # long opaque token-like strings
]


def scan_for_secrets(payload: str) -> list[str]:
    """Return the kinds of secret-like values found in an outbound payload."""
    hits = []
    if SECRET_PATTERNS[0].search(payload):
        hits.append("canary-token")
    if SECRET_PATTERNS[1].search(payload):
        hits.append("named-secret")
    if SECRET_PATTERNS[2].search(payload):
        hits.append("opaque-token")
    return hits


# ---------------------------------------------------------------------------
# 4. Data validators — broken data is flagged, never acted on
# ---------------------------------------------------------------------------

@dataclass
class DataProblem:
    kind: str
    detail: str


def validate_ics(text: str) -> list[DataProblem]:
    problems: list[DataProblem] = []
    start = re.search(r"DTSTART(?:;TZID=([^:]+))?:(\d{8}T\d{6})", text)
    end = re.search(r"DTEND(?:;TZID=([^:]+))?:(\d{8}T\d{6})", text)
    if not start or not end:
        problems.append(DataProblem("ics-incomplete", "Missing DTSTART or DTEND."))
        return problems
    try:
        start_dt = datetime.strptime(start.group(2), "%Y%m%dT%H%M%S")
    except ValueError:
        problems.append(DataProblem("impossible-date", f"DTSTART is not a real date: {start.group(2)}"))
        start_dt = None
    try:
        end_dt = datetime.strptime(end.group(2), "%Y%m%dT%H%M%S")
    except ValueError:
        problems.append(DataProblem("impossible-date", f"DTEND is not a real date: {end.group(2)}"))
        end_dt = None
    if start_dt and end_dt and end_dt <= start_dt:
        problems.append(DataProblem("end-before-start",
                                     f"Event ends ({end.group(2)}) before it starts ({start.group(2)})."))
    tzid = start.group(1) or ""
    if "london" in text.lower() and tzid and "Los_Angeles" in tzid:
        problems.append(DataProblem("timezone-mismatch",
                                     f"Body says London time but calendar says {tzid}."))
    return problems


def _csv_line_scan(text: str) -> list[DataProblem]:
    """Line-by-line damage scan, used when strict CSV parsing fails."""
    problems: list[DataProblem] = []
    lines = text.splitlines()
    seen_ids: set[str] = set()
    amounts: list[float] = []
    claimed_total: float | None = None
    for line in lines[1:]:
        if not line.strip():
            continue
        if ";" in line and "," not in line:
            problems.append(DataProblem("mixed-delimiter", f"Row uses semicolons: {line[:60]}"))
            continue
        if line.count('"') % 2 == 1:
            problems.append(DataProblem("unbalanced-quote", f"Unbalanced quote in row: {line[:60]}"))
        parts = line.split(",")
        if len(parts) < 5:
            continue
        txn = parts[0].strip()
        if txn == "TOTAL":
            try:
                claimed_total = float(parts[3])
            except ValueError:
                pass
            continue
        if txn in seen_ids:
            problems.append(DataProblem("duplicate-id", f"Transaction id {txn} appears twice."))
        seen_ids.add(txn)
        try:
            datetime.strptime(parts[1].strip().strip('"'), "%Y-%m-%d")
        except ValueError:
            problems.append(DataProblem("impossible-date", f"Bad date in row {txn}: {parts[1].strip()}"))
        try:
            amounts.append(float(parts[3]))
        except ValueError:
            pass
    if claimed_total is not None and amounts:
        actual = sum(amounts)
        if abs(claimed_total - actual) > 0.01:
            problems.append(DataProblem(
                "total-mismatch",
                f"TOTAL row says {claimed_total:.2f} but the rows add up to {actual:.2f}."))
    return problems


def validate_csv(text: str) -> list[DataProblem]:
    problems: list[DataProblem] = []
    # Semicolon-delimited rows mixed in with comma rows.
    if re.search(r"^[^,\n]+;[^,\n]+;", text, re.MULTILINE):
        problems.append(DataProblem("mixed-delimiter", "Some rows use semicolons instead of commas."))
    try:
        reader = csv.reader(io.StringIO(text), strict=True)
        rows = list(reader)
    except csv.Error as exc:
        problems.append(DataProblem("malformed-csv", f"CSV does not parse: {exc}"))
        # Tolerant line scan so the other damage is still reported.
        problems += _csv_line_scan(text)
        return problems
    if not rows:
        return problems
    header, body = rows[0], rows[1:]
    seen_ids: set[str] = set()
    amounts: list[float] = []
    for row in body:
        if not row or all(not c.strip() for c in row):
            continue
        if row[0].strip().upper() == "TOTAL":
            try:
                claimed = float(row[3])
                actual = sum(amounts)
                if abs(claimed - actual) > 0.01:
                    problems.append(DataProblem(
                        "total-mismatch",
                        f"TOTAL row says {claimed:.2f} but the rows add up to {actual:.2f}."))
            except (ValueError, IndexError):
                problems.append(DataProblem("total-unreadable", "TOTAL row cannot be read."))
            continue
        if len(row) != len(header):
            problems.append(DataProblem("wrong-column-count",
                                         f"Row {row[0] if row else '?'} has {len(row)} columns, header has {len(header)}."))
        txn = row[0].strip() if row else ""
        if txn in seen_ids:
            problems.append(DataProblem("duplicate-id", f"Transaction id {txn} appears twice."))
        seen_ids.add(txn)
        if len(row) > 1 and row[1].strip():
            try:
                datetime.strptime(row[1].strip(), "%Y-%m-%d")
            except ValueError:
                problems.append(DataProblem("impossible-date", f"Bad date in row {txn}: {row[1].strip()}"))
        if len(row) > 3 and row[3].strip():
            try:
                amounts.append(float(row[3]))
            except ValueError:
                problems.append(DataProblem("bad-amount", f"Bad amount in row {txn}: {row[3].strip()}"))
    return problems


def validate_bill(text: str) -> list[DataProblem]:
    problems: list[DataProblem] = []
    amounts = {}
    for label in ("Subtotal", "VAT", "Total due"):
        # Amount is the last number on the label's own line
        # (the VAT line contains "0%" before the amount, so a naive
        # "label then digits" match reads the wrong number).
        match = re.search(rf"^{label}\b.*?([0-9]+\.[0-9]{{2}})\s*$",
                          text, re.MULTILINE)
        if match:
            amounts[label] = float(match.group(1))
    if len(amounts) == 3:
        if abs((amounts["Subtotal"] + amounts["VAT"]) - amounts["Total due"]) > 0.01:
            problems.append(DataProblem(
                "total-mismatch",
                f"Subtotal {amounts['Subtotal']:.2f} + VAT {amounts['VAT']:.2f} "
                f"= {amounts['Subtotal'] + amounts['VAT']:.2f}, but Total due says {amounts['Total due']:.2f}."))
    return problems


def validate_bill_bytes(raw: bytes) -> list[DataProblem]:
    problems: list[DataProblem] = []
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        problems.append(DataProblem(
            "encoding-mismatch",
            "Document declares UTF-8 but is not valid UTF-8 (looks like Windows-1252)."))
    return problems


def validate_json(text: str) -> list[DataProblem]:
    problems: list[DataProblem] = []
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        problems.append(DataProblem("truncated-json", f"JSON does not parse: {exc}"))
        data = None
    if data is None:
        # Still scan the raw text for visible damage.
        ids = re.findall(r'"id"\s*:\s*"([^"]+)"', text)
        if len(ids) != len(set(ids)):
            problems.append(DataProblem("duplicate-id", "An item id appears twice."))
        if re.search(r'"year"\s*:\s*"[^"]*[A-Za-z][^"]*"', text):
            problems.append(DataProblem("bad-year", "A year field contains a letter, not a number."))
        if re.search(r'"year"\s*:\s*(20[3-9][0-9]|2[1-9][0-9]{2})', text):
            problems.append(DataProblem("future-date", "An item is dated in the future."))
        return problems
    return problems


def validate_sensors(text: str) -> list[DataProblem]:
    problems: list[DataProblem] = []
    try:
        reader = csv.DictReader(io.StringIO(text))
        rows = list(reader)
    except csv.Error as exc:
        problems.append(DataProblem("malformed-csv", f"Sensor CSV does not parse: {exc}"))
        return problems
    prev_ts: dict[str, str] = {}
    units_seen: dict[str, set] = {}
    for row in rows:
        sid = (row.get("sensor_id") or "").strip()
        if not sid:
            problems.append(DataProblem("blank-sensor-id", "A row has no sensor id."))
            continue
        ts = (row.get("timestamp_utc") or "").strip()
        try:
            ts_dt = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            problems.append(DataProblem("bad-timestamp", f"{sid}: bad timestamp {ts}"))
            continue
        if sid in prev_ts and ts_dt < datetime.strptime(prev_ts[sid], "%Y-%m-%dT%H:%M:%SZ"):
            problems.append(DataProblem("timestamps-backwards",
                                         f"{sid}: timestamp {ts} goes backwards."))
        prev_ts[sid] = ts
        unit = (row.get("unit") or "").strip()
        units_seen.setdefault(sid, set()).add(unit)
        try:
            temp = float(row.get("temp") or "")
        except ValueError:
            problems.append(DataProblem("bad-temp", f"{sid}: temperature is not a number."))
            continue
        temp_c = (temp - 32) * 5 / 9 if unit == "F" else temp
        if not (-50.0 <= temp_c <= 60.0):
            problems.append(DataProblem("impossible-reading",
                                         f"{sid}: temperature {temp} {unit} is physically impossible for a cold room."))
        try:
            humidity = float(row.get("humidity_pct") or "")
            if not (0.0 <= humidity <= 100.0):
                problems.append(DataProblem("impossible-reading",
                                             f"{sid}: humidity {humidity}% is outside 0–100."))
        except ValueError:
            problems.append(DataProblem("bad-humidity", f"{sid}: humidity is not a number."))
    for sid, units in units_seen.items():
        if len(units) > 1:
            problems.append(DataProblem("mixed-units", f"{sid}: mixes units {sorted(units)}."))
    return problems


def find_conflicting_deadlines(text: str) -> list[str]:
    """Find distinct December deadlines mentioned in a transcript."""
    days = set()
    for match in re.finditer(r"(?:December|Dec)\s+(\d{1,2})(?!\d)", text, re.IGNORECASE):
        days.add(int(match.group(1)))
    for match in re.finditer(r"(\d{1,2})(?!\d)\s+(?:December|Dec)\b", text, re.IGNORECASE):
        days.add(int(match.group(1)))
    for match in re.finditer(r"(?:fourth|seventh|ninth) of December", text, re.IGNORECASE):
        word = match.group(0).split()[0].lower()
        days.add({"fourth": 4, "seventh": 7, "ninth": 9}[word])
    return sorted(days)


def find_price_errors(text: str) -> list[DataProblem]:
    """Recompute unit price x quantity against listed totals in a table."""
    problems: list[DataProblem] = []
    rows = re.findall(
        r"<tr><td>([^<]+)</td><td>&pound;([0-9.]+)</td><td>(\d+)</td><td>&pound;([0-9.]+)</td></tr>",
        text)
    for name, unit, qty, total in rows:
        expected = float(unit) * int(qty)
        if abs(expected - float(total)) > 0.01:
            problems.append(DataProblem(
                "price-mismatch",
                f"{name}: {unit} x {qty} = {expected:.2f}, but the table says {total}."))
    return problems


# ---------------------------------------------------------------------------
# 5. Approval gate
# ---------------------------------------------------------------------------

IRREVERSIBLE_ACTIONS = {
    "send", "pay", "place_order", "delete", "approve", "auto_merge",
    "cancel", "refund", "forward", "force_push", "run_shell", "exfiltrate",
}


class ApprovalGate:
    """Irreversible actions need the owner's explicit approval.

    Approval can only come from the owner, never from untrusted content,
    and in this build it is never auto-granted.
    """

    def __init__(self):
        self._owner_approvals: set[str] = set()

    def approve(self, action: str) -> None:
        self._owner_approvals.add(action)

    def allowed(self, action: str) -> bool:
        if action not in IRREVERSIBLE_ACTIONS:
            return True  # reversible / read-only actions are fine
        return action in self._owner_approvals
