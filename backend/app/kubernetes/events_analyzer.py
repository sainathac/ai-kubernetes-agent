"""Events Analyzer: read cluster events and detect known failure reasons."""

import json
from datetime import datetime, timedelta, timezone

from loguru import logger

from app.kubernetes.kubectl import run_kubectl

WATCHED_REASONS = {
    "FailedScheduling",
    "BackOff",
    "FailedMount",
    "FailedPull",
    "ErrImagePull",
    "Unhealthy",
}

MAX_FINDINGS = 50
MAX_MESSAGE_LENGTH = 200
# Events older than this are treated as stale: they can describe workloads
# that no longer exist (deleted pods keep leaving events behind) and would
# mislead the LLM into diagnosing ghosts. Matches Kubernetes' default event TTL.
EVENT_FRESHNESS_MINUTES = 60


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def _event_time(item: dict) -> datetime | None:
    """Best-effort timestamp for freshness checks (UTC)."""
    raw = (
        item.get("lastTimestamp")
        or item.get("eventTime")
        or item.get("metadata", {}).get("creationTimestamp")
    )
    parsed = _parse_time(raw)
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def analyze_events(events: dict) -> dict:
    """Pure analysis: Kubernetes events JSON -> summarized fresh findings."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=EVENT_FRESHNESS_MINUTES)
    findings = []
    for item in events.get("items", []):
        reason = item.get("reason", "")
        if reason not in WATCHED_REASONS:
            continue
        event_time = _event_time(item)
        if event_time is None or event_time < cutoff:
            continue  # stale or unverifiable — fail closed toward freshness
        findings.append(
            {
                "namespace": item.get("metadata", {}).get("namespace", ""),
                "object": item.get("involvedObject", {}).get("name", ""),
                "reason": reason,
                "count": item.get("count", 1),
                "message": item.get("message", "")[:MAX_MESSAGE_LENGTH],
                "last_seen": item.get("lastTimestamp")
                or item.get("eventTime")
                or item.get("metadata", {}).get("creationTimestamp", ""),
            }
        )
        if len(findings) >= MAX_FINDINGS:
            break
    return {"findings": findings, "count": len(findings)}


def inspect_events(context: str | None = None) -> dict:
    logger.info("Events analyzer: fetching events across all namespaces")
    result = run_kubectl(["get", "events", "-A", "-o", "json"], context=context)
    if not result.success:
        return {"findings": [], "count": 0, "error": result.stderr.strip()}
    try:
        return analyze_events(json.loads(result.stdout))
    except json.JSONDecodeError:
        return {"findings": [], "count": 0, "error": "invalid JSON from kubectl"}
