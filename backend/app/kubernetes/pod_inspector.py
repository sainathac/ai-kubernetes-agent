"""Pod Inspector: get pod status and detect unhealthy pods."""

import json
from datetime import datetime, timezone

from loguru import logger

from app.kubernetes.kubectl import run_kubectl

STUCK_CONTAINER_CREATING_SECONDS = 120

PROBLEM_WAITING_REASONS = {
    "CrashLoopBackOff",
    "ImagePullBackOff",
    "ErrImagePull",
    "ErrImageNeverPull",
    "CreateContainerConfigError",
    "CreateContainerError",
    "InvalidImageName",
    "RunContainerError",
}


def _parse_time(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def _pod_status(item: dict) -> str | None:
    """Return a problem status label for this pod, or None if healthy."""
    status = item.get("status", {})
    phase = status.get("phase", "")
    now = datetime.now(timezone.utc)

    for container_status in status.get("containerStatuses", []):
        waiting = (container_status.get("state") or {}).get("waiting") or {}
        terminated = (container_status.get("state") or {}).get("terminated") or {}
        last_terminated = (container_status.get("lastState") or {}).get("terminated") or {}

        reason = waiting.get("reason") or terminated.get("reason") or last_terminated.get("reason")
        if reason == "OOMKilled":
            return "OOMKilled"
        if reason in PROBLEM_WAITING_REASONS:
            return reason
        if terminated.get("exitCode") not in (None, 0) and phase == "Failed":
            return "Error"

    if phase == "Failed":
        return "Error"

    # A Running pod that keeps restarting is crash-looping even when the
    # current container state is 'terminated' rather than 'waiting'.
    restarts = sum(cs.get("restartCount", 0) for cs in status.get("containerStatuses", []))
    if phase == "Running" and restarts >= 3:
        return "CrashLoopBackOff"

    if phase == "Pending":
        created = _parse_time(item.get("metadata", {}).get("creationTimestamp", ""))
        age = (now - created).total_seconds() if created else 0
        waiting_reasons = [
            (cs.get("state") or {}).get("waiting", {}).get("reason")
            for cs in status.get("containerStatuses", [])
        ]
        if "ContainerCreating" in waiting_reasons and age > STUCK_CONTAINER_CREATING_SECONDS:
            return "ContainerCreating"
        return "Pending"
    if phase == "Succeeded" or phase == "Running":
        return None
    return phase or None


def _exit_code(item: dict) -> int | None:
    """Exit code of the failed container: current state, else lastState
    (crashloops sit in 'waiting' between backoffs but keep the prior code)."""
    for container_status in item.get("status", {}).get("containerStatuses", []):
        state = container_status.get("state") or {}
        terminated = state.get("terminated") or {}
        if "exitCode" in terminated:
            return terminated["exitCode"]
        last_terminated = (container_status.get("lastState") or {}).get("terminated") or {}
        if "exitCode" in last_terminated:
            return last_terminated["exitCode"]
    return None


def analyze_pods(pods: dict) -> dict:
    """Pure analysis: Kubernetes pods JSON -> structured finding."""
    problematic = []
    for item in pods.get("items", []):
        problem = _pod_status(item)
        if problem:
            problematic.append(
                {
                    "name": item.get("metadata", {}).get("name", ""),
                    "namespace": item.get("metadata", {}).get("namespace", ""),
                    "status": problem,
                    "exit_code": _exit_code(item),
                }
            )
    return {"healthy": not problematic, "problematic_pods": problematic}


def inspect_pods(context: str | None = None) -> dict:
    logger.info("Pod inspector: fetching pods across all namespaces")
    pods = run_kubectl(["get", "pods", "-A", "-o", "json"], context=context)
    if not pods.success:
        return {"healthy": None, "problematic_pods": [], "error": pods.stderr.strip()}
    try:
        return analyze_pods(json.loads(pods.stdout))
    except json.JSONDecodeError:
        return {"healthy": None, "problematic_pods": [], "error": "invalid JSON from kubectl"}
