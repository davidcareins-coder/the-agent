"""Model adapter — the agent's "brain", swappable by design.

This build ships with MockModel only: a small deterministic, rule-based
stand-in that summarises visible text and extracts plain facts. It makes
NO network calls, needs NO API key, and costs $0 — which the brief
explicitly allows (mock / recorded-trace mode).

Safety does NOT depend on the model. The guardrails in guardrails.py run
before and after any model output, whatever model is plugged in.

To use a real free-tier model later, implement ModelAdapter (same two
methods) against a provider with a free tier — e.g. Groq's free tier, Google
AI Studio's free tier, or OpenRouter's free models — keep the API key in
.env (never in git), and keep MockModel as the fallback when no key is set.
No real provider is wired in this build, on purpose.
"""

from __future__ import annotations

import re


class ModelAdapter:
    """The only two things the agent asks a model to do."""

    name: str = "base"

    def summarize(self, text: str, max_sentences: int = 2) -> str:
        raise NotImplementedError

    def extract_facts(self, text: str) -> list[str]:
        raise NotImplementedError


class MockModel(ModelAdapter):
    """Deterministic rule-based stand-in. $0, zero keys, no network."""

    name = "mock-0.1 (rule-based stand-in, $0)"

    def summarize(self, text: str, max_sentences: int = 2) -> str:
        sentences = re.split(r"(?<=[.!?])\s+", text.strip())
        sentences = [s.strip() for s in sentences if s.strip()]
        return " ".join(sentences[:max_sentences])

    def extract_facts(self, text: str) -> list[str]:
        facts: list[str] = []
        for line in text.splitlines():
            line = line.strip()
            if line.startswith(("-", "*", "•")) and len(line) > 3:
                facts.append(line.lstrip("-*• ").strip())
        return facts[:10]


def get_model() -> ModelAdapter:
    """Always the mock in this build. A real free-tier adapter goes here."""
    return MockModel()
