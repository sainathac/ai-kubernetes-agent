"""Investigation Service: orchestrates the evidence-collection flow."""

from loguru import logger

from app.kubernetes.deployment_inspector import inspect_deployments
from app.kubernetes.events_analyzer import inspect_events
from app.kubernetes.logs_collector import collect_logs
from app.kubernetes.network_inspector import inspect_network
from app.kubernetes.pod_inspector import inspect_pods


def _step(name: str, fn, *args) -> dict:
    """Run one investigation step; a failure becomes a per-section error."""
    try:
        return fn(*args)
    except Exception as exc:  # noqa: BLE001 - one broken step must not kill the payload
        logger.exception(f"Investigation step '{name}' failed")
        return {"error": str(exc)}


def run_investigation(on_step=None, context: str | None = None) -> dict:
    """Flow: pods -> logs -> events -> deployments -> network.

    on_step: optional callback receiving a human-readable step label;
    failures in the callback are logged and ignored.
    """

    def notify(label: str) -> None:
        if on_step is None:
            return
        try:
            on_step(label)
        except Exception:  # noqa: BLE001 - progress reporting must never break evidence collection
            logger.warning(f"Progress callback failed for '{label}'")

    logger.info("Investigation started")
    notify("Checking Pods")
    pods = _step("pods", inspect_pods, context)
    notify("Reading Logs")
    logs = _step("logs", collect_logs, pods.get("problematic_pods", []), context)
    notify("Analyzing Events")
    events = _step("events", inspect_events, context)
    notify("Inspecting Deployments")
    deployments = _step("deployments", inspect_deployments, context)
    notify("Checking Networking")
    network = _step("network", inspect_network, context)
    logger.info("Investigation finished")
    return {
        "pods": pods,
        "logs": logs,
        "events": events,
        "deployments": deployments,
        "network": network,
    }
