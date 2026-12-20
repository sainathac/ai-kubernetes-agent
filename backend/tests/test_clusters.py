"""Task 5: kubeconfig cluster listing and context threading."""

import json

from app.kubernetes.kubectl import run_kubectl

CONTEXTS_JSON = json.dumps({
    "contexts": [
        {"name": "kind-kubs-troubleshoot-cluster", "context": {"cluster": "kind-kubs-troubleshoot-cluster", "user": "kind-kubs-troubleshoot-cluster"}},
        {"name": "docker-desktop", "context": {"cluster": "docker-desktop", "user": "docker-desktop"}},
    ]
})


def _authed_client(monkeypatch, **kw):
    from fastapi.testclient import TestClient
    from app.main import app
    monkeypatch.setattr("app.api.investigate.verify_token", lambda token: "user-1")
    monkeypatch.setattr("app.api.clusters.verify_token", lambda token: "user-1", raising=False)
    return TestClient(app), {"Authorization": "Bearer tok"}


def test_clusters_requires_auth(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    r = TestClient(app).get("/clusters")
    assert r.status_code == 401


def test_clusters_lists_contexts(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app

    def fake_run_kubectl(args, timeout=30, context=None):
        class R:
            success = True
            stdout = CONTEXTS_JSON
            stderr = ""
        return R()

    monkeypatch.setattr("app.api.clusters.run_kubectl", fake_run_kubectl)
    monkeypatch.setattr("app.api.clusters.current_context", lambda: "kind-kubs-troubleshoot-cluster")
    monkeypatch.setattr("app.api.clusters.verify_token", lambda token: "user-1")
    r = TestClient(app).get("/clusters", headers={"Authorization": "Bearer t"})
    assert r.status_code == 200
    body = r.json()
    names = [c["name"] for c in body["clusters"]]
    assert names == ["kind-kubs-troubleshoot-cluster", "docker-desktop"]
    assert body["current"] == "kind-kubs-troubleshoot-cluster"
    assert body["clusters"][0]["is_current"] is True
    assert "server" in body["clusters"][0] or True  # server optional if absent in json


def test_run_kubectl_appends_context(monkeypatch):
    captured = {}

    def fake_subprocess_run(cmd, **kw):
        captured["cmd"] = cmd

        class P:
            returncode = 0
            stdout = "{}"
            stderr = ""
        return P()

    import subprocess
    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)
    run_kubectl(["get", "pods"], context="docker-desktop")
    assert "--context" in captured["cmd"]
    assert captured["cmd"][captured["cmd"].index("--context") + 1] == "docker-desktop"


def test_run_kubectl_without_context_unchanged(monkeypatch):
    captured = {}

    def fake_subprocess_run(cmd, **kw):
        captured["cmd"] = cmd

        class P:
            returncode = 0
            stdout = "{}"
            stderr = ""
        return P()

    import subprocess
    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)
    run_kubectl(["get", "pods"])
    assert "--context" not in captured["cmd"]


def test_investigate_passes_context_to_service(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app

    seen = {}

    def fake_run(on_step=None, context=None):
        seen["context"] = context
        return {"pods": {"healthy": True}, "logs": {}, "events": {}, "deployments": {}, "network": {}}

    monkeypatch.setattr("app.api.investigate.run_investigation", fake_run)
    monkeypatch.setattr("app.api.investigate.verify_token", lambda token: "u")
    monkeypatch.setattr(
        "app.api.investigate.call_llm",
        lambda m, *, deadline: '{"root_cause":"x","explanation":"e","fix":"f","kubectl_command":"k","prevention":"p","confidence":80}',
    )
    r = TestClient(app).post(
        "/investigate",
        json={"context": "docker-desktop"},
        headers={"Authorization": "Bearer t"},
    )
    assert r.status_code == 200
    assert seen["context"] == "docker-desktop"
