"""Deployment Inspector: check replica availability and rollout health."""

import json

from loguru import logger

from app.kubernetes.kubectl import run_kubectl


def analyze_deployments(deployments: dict) -> dict:
    """Pure analysis: Kubernetes deployments JSON -> structured finding."""
    problematic = []
    for item in deployments.get("items", []):
        metadata = item.get("metadata", {})
        spec = item.get("spec", {})
        status = item.get("status", {})

        desired = spec.get("replicas", 0)
        available = status.get("availableReplicas", 0) or 0
        unavailable = status.get("unavailableReplicas", 0) or 0

        condition_problems = []
        for condition in status.get("conditions", []):
            if condition.get("status") == "False" and condition.get("type") in (
                "Available",
                "Progressing",
            ):
                condition_problems.append(
                    {"type": condition.get("type"), "reason": condition.get("reason", "")}
                )

        if unavailable > 0 or available < desired or condition_problems:
            problematic.append(
                {
                    "name": metadata.get("name", ""),
                    "namespace": metadata.get("namespace", ""),
                    "desired_replicas": desired,
                    "available_replicas": available,
                    "unavailable_replicas": unavailable,
                    "condition_problems": condition_problems,
                }
            )
    return {"healthy": not problematic, "problematic_deployments": problematic}


def inspect_deployments(context: str | None = None) -> dict:
    logger.info("Deployment inspector: fetching deployments across all namespaces")
    result = run_kubectl(["get", "deployments", "-A", "-o", "json"], context=context)
    if not result.success:
        return {"healthy": None, "problematic_deployments": [], "error": result.stderr.strip()}
    try:
        return analyze_deployments(json.loads(result.stdout))
    except json.JSONDecodeError:
        return {"healthy": None, "problematic_deployments": [], "error": "invalid JSON from kubectl"}
