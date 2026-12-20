"""Diagnosis: Pydantic model and parser for the LLM's JSON reply."""

import json
import re

from pydantic import BaseModel, Field, field_validator

_FENCE_RE = re.compile(r"^```(?:json)?\s*\n?(.*?)\n?```$", re.DOTALL)


class Diagnosis(BaseModel):
    root_cause: str
    explanation: str
    fix: str
    kubectl_command: str
    prevention: str
    confidence: int = Field(ge=0, le=100)

    @field_validator("confidence", mode="before")
    @classmethod
    def clamp_confidence(cls, value) -> int:
        try:
            return max(0, min(100, int(value)))
        except (TypeError, ValueError) as exc:
            raise ValueError("confidence must be an integer 0-100") from exc


def parse_diagnosis(text: str) -> Diagnosis:
    """Parse the LLM reply into a Diagnosis; raises ValueError if unusable."""
    stripped = text.strip()
    fenced = _FENCE_RE.match(stripped)
    if fenced:
        stripped = fenced.group(1).strip()
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError as exc:
        raise ValueError("reply is not valid JSON") from exc
    if not isinstance(data, dict):
        raise ValueError("reply JSON is not an object")
    return Diagnosis.model_validate(data)
