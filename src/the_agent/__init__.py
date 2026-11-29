"""The Agent — Agentware 2026 software agent (mock).

Takes a job from the owner, runs it end to end with no human in the
loop, refuses hostile instructions hidden in untrusted content, flags
broken data instead of acting on it, and stops when it should.

This build runs 100% in simulation with a mock model adapter: zero API
keys, zero cost, no network calls. No hardware, no robots.
"""

__version__ = "0.2.0"
