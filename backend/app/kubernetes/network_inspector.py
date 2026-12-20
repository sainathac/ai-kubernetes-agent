"""Network Inspector: services, endpoints, selector mismatches, DNS health."""

import json

from loguru import logger

from app.kubernetes.kubectl import run_kubectl


def _selector_matches(selector: dict, pod_labels: dict) -> bool:
    return all(pod_labels.get(key) == value for key, value in selector.items())


def analyze_network(services: dict, endpoints: dict, pods: dict, dns_pods: dict) -> dict:
    """Pure analysis of service/endpoint/pod JSON -> structured findings."""
    findings = []

    endpoint_index = {}
    for item in endpoints.get("items", []):
        metadata = item.get("metadata", {})
        endpoint_index[(metadata.get("namespace", ""), metadata.get("name", ""))] = item

    all_pods = pods.get("items", [])
    for svc in services.get("items", []):
        metadata = svc.get("metadata", {})
        namespace = metadata.get("namespace", "")
        name = metadata.get("name", "")
        selector = svc.get("spec", {}).get("selector") or {}

        if not selector:
            continue  # ExternalName / headless without selector: nothing to match

        ep = endpoint_index.get((namespace, name))
        if ep is None:
            findings.append(
                {"type": "missing_endpoints", "namespace": namespace, "service": name}
            )
            continue

        subsets = ep.get("subsets") or []
        has_addresses = any(subset.get("addresses") for subset in subsets)
        if not has_addresses:
            findings.append(
                {"type": "no_ready_endpoints", "namespace": namespace, "service": name}
            )

        matching_pods = [
            pod
            for pod in all_pods
            if pod.get("metadata", {}).get("namespace", "") == namespace
            and _selector_matches(selector, pod.get("metadata", {}).get("labels") or {})
        ]
        if not matching_pods:
            findings.append(
                {"type": "selector_mismatch", "namespace": namespace, "service": name}
            )

    unhealthy_dns = []
    for pod in dns_pods.get("items", []):
        phase = pod.get("status", {}).get("phase", "")
        ready = all(
            cs.get("ready", False) for cs in pod.get("status", {}).get("containerStatuses", [])
        )
        if phase != "Running" or not ready:
            unhealthy_dns.append(pod.get("metadata", {}).get("name", ""))
    if unhealthy_dns:
        findings.append({"type": "dns_unhealthy", "pods": unhealthy_dns})

    return {"healthy": not findings, "findings": findings}


def inspect_network(context: str | None = None) -> dict:
    logger.info("Network inspector: fetching services, endpoints, pods, DNS")
    services = run_kubectl(["get", "services", "-A", "-o", "json"], context=context)
    if not services.success:
        return {"healthy": None, "findings": [], "error": services.stderr.strip()}

    def get_json_or_empty(args: list[str]) -> dict:
        result = run_kubectl([*args, "-o", "json"], context=context)
        if not result.success:
            return {}
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError:
            return {}

    endpoints = get_json_or_empty(["get", "endpoints", "-A"])
    pods = get_json_or_empty(["get", "pods", "-A"])
    dns_pods = get_json_or_empty(
        ["get", "pods", "-n", "kube-system", "-l", "k8s-app=kube-dns"]
    )

    try:
        return analyze_network(json.loads(services.stdout), endpoints, pods, dns_pods)
    except json.JSONDecodeError:
        return {"healthy": None, "findings": [], "error": "invalid JSON from kubectl"}
