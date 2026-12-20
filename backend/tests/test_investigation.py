import json
from datetime import datetime, timedelta, timezone

from app.kubernetes.deployment_inspector import analyze_deployments
from app.kubernetes.events_analyzer import analyze_events
from app.kubernetes.kubectl import KubectlResult
from app.kubernetes.network_inspector import analyze_network
from app.kubernetes.pod_inspector import analyze_pods


def test_kubectl_executor_structured_failure(monkeypatch):
    import subprocess

    def fake_run(*args, **kwargs):
        raise FileNotFoundError("kubectl")

    monkeypatch.setattr(subprocess, "run", fake_run)
    from app.kubernetes.kubectl import run_kubectl

    result = run_kubectl(["get", "pods"])
    assert result.success is False
    assert result.exit_code == 127
    assert "not found" in result.stderr


def test_pod_inspector_detects_crashloop():
    pods = {
        "items": [
            {
                "metadata": {"name": "payment-service", "namespace": "default"},
                "status": {
                    "phase": "Running",
                    "containerStatuses": [
                        {
                            "state": {
                                "waiting": {"reason": "CrashLoopBackOff", "message": "back-off"}
                            },
                            "lastState": {"terminated": {"exitCode": 1}},
                        }
                    ],
                },
            },
            {
                "metadata": {"name": "fine", "namespace": "default"},
                "status": {
                    "phase": "Running",
                    "containerStatuses": [{"state": {"running": {"startedAt": "2026-01-01T00:00:00Z"}}}],
                },
            },
        ]
    }
    result = analyze_pods(pods)
    assert result["healthy"] is False
    assert result["problematic_pods"] == [
        {"name": "payment-service", "namespace": "default", "status": "CrashLoopBackOff", "exit_code": 1}
    ]


def test_pod_inspector_detects_pending_and_oom():
    pods = {
        "items": [
            {
                "metadata": {"name": "waiting", "namespace": "default", "creationTimestamp": "2026-01-01T00:00:00Z"},
                "status": {"phase": "Pending", "containerStatuses": []},
            },
            {
                "metadata": {"name": "memory-hog", "namespace": "default"},
                "status": {
                    "phase": "Running",
                    "containerStatuses": [
                        {
                            "state": {"terminated": {"exitCode": 137}},
                            "lastState": {"terminated": {"reason": "OOMKilled", "exitCode": 137}},
                        }
                    ],
                },
            },
        ]
    }
    result = analyze_pods(pods)
    statuses = {p["name"]: p["status"] for p in result["problematic_pods"]}
    assert statuses == {"waiting": "Pending", "memory-hog": "OOMKilled"}


def test_events_analyzer_filters_watched_reasons():
    fresh = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat().replace("+00:00", "Z")
    events = {
        "items": [
            {"reason": "BackOff", "message": "back-off restarting", "involvedObject": {"name": "web"}, "metadata": {"namespace": "default"}, "count": 4, "lastTimestamp": fresh},
            {"reason": "Scheduled", "message": "successfully assigned", "involvedObject": {"name": "web"}, "metadata": {"namespace": "default"}, "count": 1},
            {"reason": "Unhealthy", "message": "Readiness probe failed", "involvedObject": {"name": "api"}, "metadata": {"namespace": "default"}, "count": 2, "lastTimestamp": fresh},
        ]
    }
    result = analyze_events(events)
    assert result["count"] == 2
    assert {f["reason"] for f in result["findings"]} == {"BackOff", "Unhealthy"}


def test_events_analyzer_drops_stale_events():
    """Events older than the freshness window are ghosts of the past (e.g.
    deleted workloads) and must not pollute a fresh investigation."""
    stale = (datetime.now(timezone.utc) - timedelta(hours=16)).isoformat().replace("+00:00", "Z")
    fresh = (datetime.now(timezone.utc) - timedelta(minutes=3)).isoformat().replace("+00:00", "Z")
    events = {
        "items": [
            {"reason": "BackOff", "message": "old ghost event", "involvedObject": {"name": "gone"}, "metadata": {"namespace": "default"}, "count": 13, "lastTimestamp": stale},
            {"reason": "ErrImagePull", "message": "fresh failure", "involvedObject": {"name": "web"}, "metadata": {"namespace": "default"}, "count": 2, "lastTimestamp": fresh},
        ]
    }
    result = analyze_events(events)
    assert result["count"] == 1
    assert result["findings"][0]["reason"] == "ErrImagePull"


def test_events_analyzer_excludes_unparseable_timestamps():
    events = {
        "items": [
            {"reason": "BackOff", "message": "no timestamp at all", "involvedObject": {"name": "x"}, "metadata": {"namespace": "default"}, "count": 1},
            {"reason": "BackOff", "message": "garbage timestamp", "involvedObject": {"name": "y"}, "metadata": {"namespace": "default"}, "count": 1, "lastTimestamp": "not-a-date"},
        ]
    }
    result = analyze_events(events)
    assert result["count"] == 0


def test_deployment_inspector_detects_unavailable():
    deployments = {
        "items": [
            {
                "metadata": {"name": "checkout", "namespace": "shop"},
                "spec": {"replicas": 3},
                "status": {"availableReplicas": 1, "unavailableReplicas": 2, "conditions": []},
            },
            {
                "metadata": {"name": "ok", "namespace": "shop"},
                "spec": {"replicas": 2},
                "status": {"availableReplicas": 2, "unavailableReplicas": 0, "conditions": [{"type": "Available", "status": "True"}]},
            },
        ]
    }
    result = analyze_deployments(deployments)
    assert result["healthy"] is False
    assert [d["name"] for d in result["problematic_deployments"]] == ["checkout"]


def test_network_inspector_detects_missing_endpoints_and_selector_mismatch():
    services = {
        "items": [
            {"metadata": {"name": "orphan", "namespace": "default"}, "spec": {"selector": {"app": "gone"}}},
            {"metadata": {"name": "mismatch", "namespace": "default"}, "spec": {"selector": {"app": "web"}}},
            {"metadata": {"name": "healthy", "namespace": "default"}, "spec": {"selector": {"app": "api"}}},
        ]
    }
    endpoints = {
        "items": [
            {
                "metadata": {"name": "mismatch", "namespace": "default"},
                "subsets": [{"addresses": [{"ip": "10.0.0.1"}]}],
            },
            {
                "metadata": {"name": "healthy", "namespace": "default"},
                "subsets": [{"addresses": [{"ip": "10.0.0.2"}]}],
            },
        ]
    }
    pods = {
        "items": [
            {"metadata": {"name": "api-1", "namespace": "default", "labels": {"app": "api"}}},
            {"metadata": {"name": "other-1", "namespace": "default", "labels": {"app": "other"}}},
        ]
    }
    dns_pods = {"items": [{"metadata": {"name": "coredns-1"}, "status": {"phase": "Running", "containerStatuses": [{"ready": True}]}}]}

    result = analyze_network(services, endpoints, pods, dns_pods)
    types = {f["type"] for f in result["findings"]}
    assert "missing_endpoints" in types
    assert "selector_mismatch" in types
    assert "healthy" not in {f["type"] for f in result["findings"]}


def test_investigate_endpoint_returns_diagnosis_shape(monkeypatch):
    """Updated for Task 3: response is diagnosis-only (spec prompts/03)."""
    from fastapi.testclient import TestClient

    from app.main import app

    fake_payload = {
        "pods": {"healthy": False, "problematic_pods": []},
        "logs": {}, "events": {}, "deployments": {}, "network": {},
    }
    monkeypatch.setattr(
        "app.api.investigate.run_investigation", lambda on_step=None, context=None: fake_payload
    )
    monkeypatch.setattr(
        "app.api.investigate.call_llm",
        lambda messages, *, deadline: '{"root_cause": "rc", "explanation": "ex", "fix": "fx", "kubectl_command": "kc", "prevention": "prev", "confidence": 90}',
    )
    monkeypatch.setattr("app.api.investigate.verify_token", lambda token: "user-1")
    client = TestClient(app)
    response = client.post("/investigate", headers={"Authorization": "Bearer tok"})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert "investigation" not in body
    assert set(body["diagnosis"]) == {
        "root_cause", "explanation", "fix", "kubectl_command", "prevention", "confidence",
    }


def test_investigation_service_isolates_step_failures(monkeypatch):
    import app.kubernetes.investigation_service as service

    def boom(context=None):
        raise RuntimeError("kubectl exploded")

    monkeypatch.setattr(service, "inspect_pods", boom)
    monkeypatch.setattr(service, "collect_logs", lambda pods, context=None: {})
    monkeypatch.setattr(service, "inspect_events", lambda context=None: {})
    monkeypatch.setattr(service, "inspect_deployments", lambda context=None: {})
    monkeypatch.setattr(service, "inspect_network", lambda context=None: {})

    result = service.run_investigation()
    assert "kubectl exploded" in result["pods"]["error"]
    assert result["events"] == {}


def test_crashloop_flagged_by_restart_count():
    """Restarting pod in Running phase with terminated state must be flagged
    (waiting/CrashLoopBackOff is only visible between backoffs)."""
    from app.kubernetes.pod_inspector import analyze_pods

    pods = {"items": [{
        "metadata": {"name": "payment-service", "namespace": "default", "creationTimestamp": "2026-01-01T00:00:00Z"},
        "status": {
            "phase": "Running",
            "containerStatuses": [{
                "restartCount": 5,
                "state": {"terminated": {"reason": "Error", "exitCode": 1}},
                "lastState": {"terminated": {"reason": "Error", "exitCode": 1}},
            }],
        },
    }]}
    result = analyze_pods(pods)
    assert result["healthy"] is False
    assert result["problematic_pods"][0]["status"] == "CrashLoopBackOff"


def test_pod_inspector_includes_exit_code():
    """problematic_pods carry the container exit code so the LLM can state
    'exited with code N' instead of guessing."""
    from app.kubernetes.pod_inspector import analyze_pods

    failed = {"items": [{
        "metadata": {"name": "nginx-crash-test", "namespace": "default"},
        "status": {
            "phase": "Failed",
            "containerStatuses": [{
                "state": {"terminated": {"reason": "Error", "exitCode": 1}},
            }],
        },
    }]}
    result = analyze_pods(failed)
    entry = result["problematic_pods"][0]
    assert entry["status"] == "Error"
    assert entry["exit_code"] == 1

    # CrashLoop case: fall back to lastState when current state is waiting.
    crashloop = {"items": [{
        "metadata": {"name": "web", "namespace": "default"},
        "status": {
            "phase": "Running",
            "containerStatuses": [{
                "restartCount": 4,
                "state": {"waiting": {"reason": "CrashLoopBackOff"}},
                "lastState": {"terminated": {"reason": "Error", "exitCode": 137}},
            }],
        },
    }]}
    entry2 = analyze_pods(crashloop)["problematic_pods"][0]
    assert entry2["exit_code"] == 137

    # Pending/stuck pods have no exit code -> None.
    pending = {"items": [{
        "metadata": {"name": "later", "namespace": "default", "creationTimestamp": "2026-01-01T00:00:00Z"},
        "status": {"phase": "Pending", "containerStatuses": [
            {"state": {"waiting": {"reason": "ContainerCreating"}}}
        ]},
    }]}
    entry3 = analyze_pods(pending)["problematic_pods"][0]
    assert entry3["exit_code"] is None
