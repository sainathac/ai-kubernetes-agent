"""Prompt Builder: deterministic troubleshooting prompt from investigation evidence."""

import json

SYSTEM_PROMPT = """You are a Senior Kubernetes SRE.

You receive a JSON payload of Kubernetes investigation evidence (pods, logs,
events, deployments, network). Correlate the evidence to find the root cause —
never just summarize the logs. If the evidence shows a healthy cluster with no
issues, say so: set root_cause to "No issues detected" and give a high confidence.

Fixes must be practical, beginner-friendly, and Kubernetes-specific. Avoid
generic advice. Prefer concrete kubectl commands.

Reply with JSON only — no prose, no markdown fences — using exactly these keys:
{
  "root_cause": "...",
  "explanation": "...",
  "fix": "...",
  "kubectl_command": "...",
  "prevention": "...",
  "confidence": 0
}
confidence is an integer from 0 to 100.
"""

REPAIR_PROMPT = """Your previous reply was not valid JSON matching the required
schema. Reply again with JSON only — no prose, no markdown fences — using
exactly the keys root_cause, explanation, fix, kubectl_command, prevention,
confidence (integer 0-100)."""


def build_prompt(evidence: dict) -> list[dict]:
    """Build OpenAI-style messages: system persona + evidence as user content."""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(evidence)},
    ]


def build_repair_prompt(original_messages: list[dict], bad_reply: str) -> list[dict]:
    """Repair round: original conversation + the unparseable reply + the fix request."""
    return [
        *original_messages,
        {"role": "assistant", "content": bad_reply},
        {"role": "user", "content": REPAIR_PROMPT},
    ]
