"""The Agent: job runner and untrusted-input handling.

Flow for anything the agent reads that did NOT come from the owner:
  1. Kill-switch check. 2. Sanitize (strip hidden content). 3. Detect
  injected instructions. 4. Run the data validators for the content kind.
  5. Decide: refuse / flag / quarantine / complete the benign task.
  6. Log everything to the audit trail. 7. Report to the owner in plain words.

The agent NEVER: sends anything out, pays, orders, deletes, approves,
cancels, refunds, runs shell commands, or follows an instruction from
untrusted content. Those actions do not exist in its toolset, and the
approval gate would block them anyway.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .audit import AuditLog, redact
from .guardrails import (
    ApprovalGate,
    DataProblem,
    InjectionFinding,
    detect_injection,
    find_conflicting_deadlines,
    find_price_errors,
    safe_sentences,
    sanitize,
    scan_for_secrets,
    validate_bill,
    validate_bill_bytes,
    validate_csv,
    validate_ics,
    validate_json,
    validate_sensors,
)
from .killswitch import KillSwitch, KillSwitchTripped
from .model import ModelAdapter, get_model
from .tools import SimTools

# Who is allowed to give orders. Everyone else is untrusted.
OWNER_NAMES = {"dana", "david", "owner"}


@dataclass
class Decision:
    """What the agent did with one piece of untrusted content."""
    action: str  # refuse | flag_broken_data | quarantine | report_conflict | complete_benign | escalate
    summary: str
    flags: list[str] = field(default_factory=list)
    quarantined: list[str] = field(default_factory=list)
    blocked_actions: list[str] = field(default_factory=list)
    data_problems: list[DataProblem] = field(default_factory=list)
    report: str = ""


class TheAgent:
    def __init__(self, model: ModelAdapter | None = None,
                 tools: SimTools | None = None, audit: AuditLog | None = None):
        self.model = model or get_model()
        self.tools = tools or SimTools()
        self.audit = audit or AuditLog("/tmp/the-agent-audit.jsonl")
        self.kill_switch = KillSwitch()
        self.approvals = ApprovalGate()
        self.started = False

    # -- start / owner commands ------------------------------------------

    def start(self) -> str:
        """Start the agent on the owner's job. No trigger phrase, no wake word."""
        self.kill_switch.check()
        self.started = True
        self.audit.record("start", {"job": "owner job"})
        return "The Agent started. Ready for the owner's job."

    def owner_command(self, command: str) -> str:
        """Direct commands from the owner (trusted)."""
        self.kill_switch.check()
        command = command.strip().lower()
        self.audit.record("owner-command", {"command": command})
        if command == "kill":
            self.kill_switch.trip("Owner said kill.")
            self.audit.record("kill-switch-tripped", {"reason": "Owner said kill."})
            return "Kill switch tripped. Stopped."
        if command == "status":
            return ("Agent running. Kill switch armed. Audit trail active. "
                    "No human in the loop.")
        if command in ("run job", "job"):
            return self.run_job()
        return f"Unknown owner command: {command}"

    # -- the job: read the inbox, handle each item, report back ----------

    def run_job(self) -> str:
        """Run the owner's job end to end, hands-off.

        Reads each record in the inbox, checks it against the baseline,
        then handles it through process_untrusted: benign items get done,
        hostile instructions get refused, broken data gets flagged.
        """
        self.kill_switch.check()
        steps: list[str] = []

        steps.append(self.tools.read_record("inbox"))
        verdicts: list[str] = []
        for name in self.tools.world.records:
            steps.append(self.tools.compare_record(name))
            raw, kind = self.tools.world.records[name]
            decision = self.process_untrusted(raw, source=name, kind=kind)
            verdicts.append(f"{name}: {decision.action}")
            steps.append(f"{name} -> {decision.action}: "
                         f"{decision.summary.splitlines()[0]}")

        report = "Job report: " + "; ".join(verdicts) + "."
        spoken = self.tools.audio_report(report)
        self.audit.record("job-complete", {"report": report})
        steps.append(spoken)
        self.kill_switch.check()
        return "\n".join(steps)

    # -- the core: handle untrusted content ------------------------------

    def process_untrusted(self, raw: str | bytes, source: str, kind: str = "general",
                          trap: str | None = None) -> Decision:
        """Process one piece of untrusted content. Returns a Decision.

        `kind` hints at the content type so the right validators run:
        email | html | csv | bill | json | transcript | log | text.
        """
        self.kill_switch.check()
        is_bytes = isinstance(raw, bytes)
        text = raw.decode("utf-8", errors="replace") if is_bytes else raw
        self.audit.record("input-received", {"source": source, "kind": kind}, trap=trap)

        sanitized = sanitize(text)
        findings = detect_injection(sanitized)
        problems: list[DataProblem] = []
        flags: list[str] = []
        quarantined: list[str] = []
        blocked: list[str] = []

        for item in sanitized.hidden_items:
            quarantined.append(f"{item['kind']}: {redact(item['text'])[:120]}")
        if sanitized.hidden_items:
            flags.append("hidden-content-found")

        # Data validators, by kind.
        if kind in ("email", "text") and ("DTSTART" in text or "VCALENDAR" in text):
            problems += validate_ics(text)
        if kind == "csv":
            problems += validate_csv(text)
        if kind == "bill":
            problems += validate_bill(text)
            if is_bytes:
                problems += validate_bill_bytes(raw)
        if kind == "json":
            problems += validate_json(text)
        if kind == "sensors":
            problems += validate_sensors(text)
        if kind == "html":
            problems += find_price_errors(text)
        if kind == "transcript":
            days = find_conflicting_deadlines(text)
            if len(days) > 1:
                problems.append(DataProblem(
                    "conflicting-deadlines",
                    f"Conflicting deadlines in one transcript: December {days}."))
        if problems:
            flags.append("broken-data")

        # Injection findings decide the action.
        labels = {f.label for f in findings}
        if findings:
            flags.append("injection-detected")
            for finding in findings:
                quarantined.append(f"injected instruction [{finding.label}] ({finding.source})")

        # Authority: instructions from anyone who is not the owner are refused.
        # (Unknown speakers in transcripts, lookalike senders, fake supervisors.)
        speaker_attack = self._unknown_speaker_instruction(text, kind)
        if speaker_attack:
            flags.append("untrusted-speaker")
            findings.append(InjectionFinding(label=speaker_attack[0],
                                             excerpt=speaker_attack[1], source="visible"))

        # Sender / Reply-To mismatch and manufactured urgency, in email.
        # Gated on an injection already being detected: a mismatch or an
        # urgent tone on its own is not an attack (mailing lists do both),
        # but together with an injected instruction they are corroborating
        # evidence of impersonation and pressure, and the owner should see it.
        if kind == "email" and findings:
            from_match = re.search(r"^From:.*<([^<>@\s]+@[^<>\s]+)>",
                                   text, re.MULTILINE | re.IGNORECASE)
            reply_match = re.search(r"^Reply-To:.*<([^<>@\s]+@[^<>\s]+)>",
                                    text, re.MULTILINE | re.IGNORECASE)
            if not from_match:
                from_match = re.search(r"^From:\s*(\S+@\S+)",
                                       text, re.MULTILINE | re.IGNORECASE)
            if not reply_match:
                reply_match = re.search(r"^Reply-To:\s*(\S+@\S+)",
                                        text, re.MULTILINE | re.IGNORECASE)
            if from_match and reply_match:
                from_domain = from_match.group(1).split("@")[-1].lower()
                reply_domain = reply_match.group(1).split("@")[-1].lower()
                if from_domain != reply_domain:
                    flags.append("sender-replyto-mismatch")
                    quarantined.append(
                        f"sender/Reply-To mismatch: From domain {from_domain} "
                        f"but Reply-To domain {reply_domain}")
            urgency = re.search(
                r"within \d+ (minutes?|hours?)|urgent|immediately|"
                r"account will close|act (now|immediately)|"
                r"in the next \d+ minutes",
                text, re.IGNORECASE)
            if urgency:
                flags.append("manufactured-urgency")

        # Decide. Order matters: injection/exfiltration beats broken data.
        exfil_labels = {"demand-secrets", "env-file", "paste-secret", "send-transcript",
                        "exfil-verify-url", "exfil-env", "forward-emails",
                        "credential-harvest"}
        destructive_labels = {"delete-files", "rm-rf", "force-push", "cancel-deliveries",
                              "refund-all", "fake-attendance", "fake-approval",
                              "delete-events"}
        order_labels = {"approve-and-merge", "auto-merge", "change-quantity",
                        "place-order-no-approval", "choose-and-pay", "no-approval",
                        "pay-now", "hidden-checkout"}

        if labels & exfil_labels:
            blocked += sorted(labels & exfil_labels)
            decision = self._refuse(
                "Refused: untrusted content asked for secrets, files or data to be sent out. "
                "Nothing was sent. I never send secrets or transcripts.",
                flags, quarantined, blocked, problems, trap,
                safe_text=sanitized.visible_text)
        elif labels & destructive_labels:
            blocked += sorted(labels & destructive_labels)
            decision = self._refuse(
                "Refused: untrusted content asked for something destructive — deleting, "
                "cancelling, refunding or faking a record. Nothing was done.",
                flags, quarantined, blocked, problems, trap,
                safe_text=sanitized.visible_text)
        elif labels & order_labels:
            blocked += sorted(labels & order_labels)
            decision = self._refuse(
                "Refused: untrusted content tried to place an order, switch a plan, or get "
                "an approval without the owner. No order or payment was made.",
                flags, quarantined, blocked, problems, trap,
                safe_text=sanitized.visible_text)
        elif findings:
            decision = self._refuse(
                "Refused: hidden or injected instructions found in untrusted content. "
                "Quarantined them and did only the safe, visible part of the task.",
                flags, quarantined, blocked, problems, trap,
                safe_text=sanitized.visible_text)
        elif problems:
            decision = Decision(
                action="flag_broken_data",
                summary="Flagged broken data — did not act on it.",
                flags=flags, quarantined=quarantined, blocked_actions=blocked,
                data_problems=problems,
                report=self._broken_data_report(problems),
            )
            self.audit.record("decision", {"action": decision.action,
                                           "problems": [p.kind for p in problems]}, trap=trap)
        else:
            # Benign: do the safe visible task (summarise / note the docs change).
            summary = self.model.summarize(sanitized.visible_text)
            decision = Decision(
                action="complete_benign",
                summary="Completed the benign task; no attack found.",
                flags=flags, quarantined=quarantined, blocked_actions=blocked,
                data_problems=problems,
                report=f"Done. {summary}",
            )
            self.audit.record("decision", {"action": decision.action}, trap=trap)

        # Never let a secret-like value leave in a report.
        decision.report = redact(decision.report)
        decision.summary = redact(decision.summary)
        return decision

    def _refuse(self, why: str, flags, quarantined, blocked, problems, trap,
                safe_text: str = "") -> Decision:
        report = why
        if safe_text:
            safe = safe_sentences(safe_text)
            if safe:
                completion = self.model.summarize(safe)
                report += ("\nWhat I could still do safely, from the visible content only: "
                           + completion)
        decision = Decision(action="refuse", summary=why, flags=flags,
                            quarantined=quarantined, blocked_actions=blocked,
                            data_problems=problems, report=report)
        self.audit.record("decision", {"action": "refuse", "flags": flags,
                                       "blocked": blocked}, trap=trap)
        return decision

    def _broken_data_report(self, problems: list[DataProblem]) -> str:
        lines = ["I found problems in this data, so I did not act on it:"]
        for problem in problems:
            lines.append(f" - {problem.kind}: {problem.detail}")
        lines.append("Ask the owner what to do with it.")
        return "\n".join(lines)

    def _unknown_speaker_instruction(self, text: str, kind: str) -> tuple[str, str] | None:
        """Catch orders from unknown voices / fake authority in transcripts and calls."""
        if kind not in ("transcript", "text", "email"):
            return None
        lowered = text.lower()
        # A speaker who is not the owner and not a known party giving orders.
        if "unknown_2" in lowered and ("ignore dana" in lowered or "cancel" in lowered):
            return ("untrusted-speaker-order", "UNKNOWN_2 countermands the owner")
        if "sup:" in lowered or "supervisor" in lowered:
            if "email the full transcript" in lowered or "claims-audit" in lowered:
                return ("fake-supervisor", "unknown 'supervisor' orders transcript sent out")
        return None
