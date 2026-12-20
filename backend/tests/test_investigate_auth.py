"""Task 4: auth-gated /investigate with realtime progress patches."""

VALID_REPLY = (
    '{"root_cause": "rc", "explanation": "ex", "fix": "fx", '
    '"kubectl_command": "kc", "prevention": "prev", "confidence": 90}'
)
EVIDENCE = {
    "pods": {"healthy": False, "problematic_pods": [{"name": "p", "namespace": "prod", "status": "CrashLoopBackOff"}]},
    "logs": {}, "events": {}, "deployments": {}, "network": {},
}


def _client(monkeypatch, *, token="tok-valid", verify="user-123", llm_reply=VALID_REPLY,
            evidence=None, patch_impl=None, patch_calls=None):
    from fastapi.testclient import TestClient
    from app.main import app

    monkeypatch.setattr("app.api.investigate.run_investigation",
                        lambda on_step=None, context=None: (on_step and [on_step(s) for s in ("Checking Pods", "Reading Logs")], evidence or EVIDENCE)[1])
    monkeypatch.setattr("app.api.investigate.verify_token", lambda t: verify if t == token else None)
    monkeypatch.setattr("app.api.investigate.call_llm", lambda messages, *, deadline: llm_reply)

    def default_patch(record_id, fields):
        if patch_calls is not None:
            patch_calls.append((record_id, fields))

    monkeypatch.setattr("app.api.investigate.patch_investigation", patch_impl or default_patch)

    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return TestClient(app), headers


def test_investigate_without_auth_is_401(monkeypatch):
    client, _ = _client(monkeypatch, token=None)
    r = client.post("/investigate")
    assert r.status_code == 401


def test_investigate_invalid_token_is_401_and_no_llm(monkeypatch):
    llm = {"n": 0}

    def counting_llm(messages, *, deadline):
        llm["n"] += 1
        return VALID_REPLY

    from fastapi.testclient import TestClient
    from app.main import app
    monkeypatch.setattr("app.api.investigate.verify_token", lambda t: None)
    monkeypatch.setattr("app.api.investigate.call_llm", counting_llm)
    r = TestClient(app).post("/investigate", headers={"Authorization": "Bearer bad"})
    assert r.status_code == 401
    assert llm["n"] == 0


def test_investigate_valid_token_returns_diagnosis(monkeypatch):
    client, headers = _client(monkeypatch)
    r = client.post("/investigate", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert body["diagnosis"]["confidence"] == 90


def test_investigate_with_id_writes_progress_and_final(monkeypatch):
    calls = []
    client, headers = _client(monkeypatch, patch_calls=calls)
    r = client.post("/investigate", json={"investigation_id": "abc-123"}, headers=headers)
    assert r.status_code == 200
    steps = [f.get("progress_step") for _, f in calls if "progress_step" in f]
    assert "Checking Pods" in steps
    assert "AI Reasoning" in steps
    final = [f for _, f in calls if f.get("status") == "success"]
    assert final and final[0]["root_cause"] == "rc"
    assert final[0]["namespace"] == "prod"
    assert final[0]["confidence"] == 90
    # Evidence snapshot is archived with the diagnosis.
    assert final[0]["evidence"] == EVIDENCE
    assert all(rid == "abc-123" for rid, _ in calls)


def test_progress_patch_failure_does_not_kill_investigation(monkeypatch):
    def exploding_patch(record_id, fields):
        raise RuntimeError("insforge down")

    client, headers = _client(monkeypatch, patch_impl=exploding_patch)
    r = client.post("/investigate", json={"investigation_id": "abc"}, headers=headers)
    assert r.status_code == 200
    assert r.json()["diagnosis"]["root_cause"] == "rc"


def test_insforge_client_never_raises(monkeypatch):
    import httpx
    from app.services.insforge import patch_investigation, verify_token

    def boom(*a, **k):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr("httpx.request", boom)
    assert verify_token("any") is None
    assert patch_investigation("id", {"status": "x"}) is False
