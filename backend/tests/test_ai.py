"""Tests for the AI reasoning layer (Task 3)."""

from app.ai.prompt_builder import build_prompt, build_repair_prompt

EVIDENCE = {
    "pods": {"healthy": False, "problematic_pods": [{"name": "p", "namespace": "d", "status": "CrashLoopBackOff"}]},
    "logs": {"d/p": {"status": "collected", "lines": ["ERROR DATABASE_URL missing"]}},
    "events": {"findings": [], "count": 0},
    "deployments": {"healthy": True, "problematic_deployments": []},
    "network": {"healthy": True, "findings": []},
}


def test_build_prompt_returns_system_and_user_messages():
    messages = build_prompt(EVIDENCE)
    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"


def test_system_prompt_demotes_sre_and_json_contract():
    system = build_prompt(EVIDENCE)[0]["content"]
    assert "Senior Kubernetes SRE" in system
    assert "JSON" in system
    for field in ("root_cause", "explanation", "fix", "kubectl_command", "prevention", "confidence"):
        assert field in system


def test_user_prompt_includes_evidence_sections():
    user = build_prompt(EVIDENCE)[1]["content"]
    for section in ("pods", "logs", "events", "deployments", "network"):
        assert section in user


def test_repair_prompt_demands_json():
    messages = build_repair_prompt([{"role": "user", "content": "evidence"}], "bad reply")
    assert messages[-1]["role"] == "user"
    assert "JSON" in messages[-1]["content"]


# --- LLM Client ---

import time

import httpx
import pytest

from app.ai.llm_client import LLMError, call_llm


def _resp(status, json_body=None):
    return httpx.Response(status, json=json_body or {})


def test_call_llm_returns_assistant_content(monkeypatch):
    def fake_post(url, *, json, timeout, headers):
        return _resp(200, {"choices": [{"message": {"content": '{"root_cause": "x"}'}}]})

    monkeypatch.setattr("app.ai.llm_client._http_post", fake_post)
    monkeypatch.setattr("app.ai.llm_client.settings", type("S", (), {
        "openrouter_api_key": "test-key", "openrouter_model": "m",
        "openrouter_base_url": "https://example.invalid/v1"})())
    out = call_llm([{"role": "user", "content": "hi"}], deadline=time.monotonic() + 120)
    assert out == '{"root_cause": "x"}'


def test_call_llm_retries_once_on_500(monkeypatch):
    calls = {"n": 0}

    def fake_post(url, *, json, timeout, headers):
        calls["n"] += 1
        return _resp(500) if calls["n"] == 1 else _resp(200, {"choices": [{"message": {"content": "ok"}}]})

    monkeypatch.setattr("app.ai.llm_client._http_post", fake_post)
    monkeypatch.setattr("app.ai.llm_client.settings", type("S", (), {
        "openrouter_api_key": "k", "openrouter_model": "m",
        "openrouter_base_url": "https://example.invalid/v1"})())
    out = call_llm([], deadline=time.monotonic() + 120)
    assert out == "ok"
    assert calls["n"] == 2


def test_call_llm_does_not_retry_400(monkeypatch):
    calls = {"n": 0}

    def fake_post(url, *, json, timeout, headers):
        calls["n"] += 1
        return _resp(400)

    monkeypatch.setattr("app.ai.llm_client._http_post", fake_post)
    monkeypatch.setattr("app.ai.llm_client.settings", type("S", (), {
        "openrouter_api_key": "k", "openrouter_model": "m",
        "openrouter_base_url": "https://example.invalid/v1"})())
    with pytest.raises(LLMError):
        call_llm([], deadline=time.monotonic() + 120)
    assert calls["n"] == 1


def test_call_llm_without_key_fails_without_http_call(monkeypatch):
    calls = {"n": 0}

    def fake_post(url, *, json, timeout, headers):
        calls["n"] += 1

    monkeypatch.setattr("app.ai.llm_client._http_post", fake_post)
    monkeypatch.setattr("app.ai.llm_client.settings", type("S", (), {
        "openrouter_api_key": "", "openrouter_model": "m",
        "openrouter_base_url": "https://example.invalid/v1"})())
    with pytest.raises(LLMError):
        call_llm([], deadline=time.monotonic() + 120)
    assert calls["n"] == 0


def test_call_llm_error_never_contains_key(monkeypatch):
    from loguru import logger as loguru_logger

    def fake_post(url, *, json, timeout, headers):
        return _resp(401)

    monkeypatch.setattr("app.ai.llm_client._http_post", fake_post)
    monkeypatch.setattr("app.ai.llm_client.settings", type("S", (), {
        "openrouter_api_key": "super-secret-key-123", "openrouter_model": "m",
        "openrouter_base_url": "https://example.invalid/v1"})())
    captured = []
    sink_id = loguru_logger.add(captured.append, level="DEBUG")
    try:
        with pytest.raises(LLMError) as excinfo:
            call_llm([], deadline=time.monotonic() + 120)
    finally:
        loguru_logger.remove(sink_id)
    assert "super-secret-key-123" not in str(excinfo.value)
    assert all("super-secret-key-123" not in str(line) for line in captured)


# --- Diagnosis parser ---

from app.ai.diagnosis import parse_diagnosis

VALID = {
    "root_cause": "rc", "explanation": "ex", "fix": "fx",
    "kubectl_command": "kubectl get pods", "prevention": "prev", "confidence": 90,
}


def test_parse_plain_json():
    import json
    d = parse_diagnosis(json.dumps(VALID))
    assert d.root_cause == "rc"
    assert d.confidence == 90


def test_parse_fenced_json():
    import json
    text = "```json\n" + json.dumps(VALID) + "\n```"
    d = parse_diagnosis(text)
    assert d.kubectl_command == "kubectl get pods"


def test_parse_missing_field_raises():
    import json
    bad = {k: v for k, v in VALID.items() if k != "fix"}
    with pytest.raises(ValueError):
        parse_diagnosis(json.dumps(bad))


def test_confidence_clamped():
    import json
    assert parse_diagnosis(json.dumps({**VALID, "confidence": 150})).confidence == 100
    assert parse_diagnosis(json.dumps({**VALID, "confidence": -5})).confidence == 0


def test_prose_without_json_raises():
    with pytest.raises(ValueError):
        parse_diagnosis("The cluster looks fine to me, no JSON here.")


# --- Endpoint integration ---

VALID_REPLY = '{"root_cause": "rc", "explanation": "ex", "fix": "fx", "kubectl_command": "kc", "prevention": "prev", "confidence": 90}'
def _authed_client(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    monkeypatch.setattr("app.api.investigate.verify_token", lambda token: "user-1")
    return TestClient(app), {"Authorization": "Bearer tok"}


HEALTHY_EVIDENCE = {"pods": {"healthy": True, "problematic_pods": []}, "logs": {}, "events": {"findings": [], "count": 0}, "deployments": {"healthy": True, "problematic_deployments": []}, "network": {"healthy": True, "findings": []}}


def _client():
    from fastapi.testclient import TestClient
    from app.main import app
    return TestClient(app)


def test_endpoint_returns_diagnosis(monkeypatch):
    monkeypatch.setattr("app.api.investigate.run_investigation", lambda on_step=None, context=None: HEALTHY_EVIDENCE)
    monkeypatch.setattr("app.api.investigate.call_llm", lambda messages, *, deadline: VALID_REPLY)
    client, headers = _authed_client(monkeypatch)
    r = client.post("/investigate", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "success"
    assert body["diagnosis"]["confidence"] == 90
    assert "investigation" not in body


def test_endpoint_all_error_evidence_short_circuits(monkeypatch):
    calls = {"n": 0}

    def fake_llm(messages, *, deadline):
        calls["n"] += 1
        return VALID_REPLY

    errored = {k: {"error": "boom"} for k in ("pods", "logs", "events", "deployments", "network")}
    monkeypatch.setattr("app.api.investigate.run_investigation", lambda on_step=None, context=None: errored)
    monkeypatch.setattr("app.api.investigate.call_llm", fake_llm)
    client, headers = _authed_client(monkeypatch)
    r = client.post("/investigate", headers=headers)
    assert r.status_code == 502
    assert calls["n"] == 0


def test_endpoint_llm_failure_returns_502(monkeypatch):
    from app.ai.llm_client import LLMError
    monkeypatch.setattr("app.api.investigate.run_investigation", lambda on_step=None, context=None: HEALTHY_EVIDENCE)

    def fake_llm(messages, *, deadline):
        raise LLMError("LLM request failed with status 500")

    monkeypatch.setattr("app.api.investigate.call_llm", fake_llm)
    client, headers = _authed_client(monkeypatch)
    r = client.post("/investigate", headers=headers)
    assert r.status_code == 502
    assert "500" in r.json()["detail"]


def test_endpoint_repairs_unparseable_reply(monkeypatch):
    replies = iter(["this is not json", VALID_REPLY])
    monkeypatch.setattr("app.api.investigate.run_investigation", lambda on_step=None, context=None: HEALTHY_EVIDENCE)
    monkeypatch.setattr("app.api.investigate.call_llm", lambda messages, *, deadline: next(replies))
    client, headers = _authed_client(monkeypatch)
    r = client.post("/investigate", headers=headers)
    assert r.status_code == 200
    assert r.json()["diagnosis"]["root_cause"] == "rc"


# --- Final review fix pass ---

def test_repair_prompt_carries_original_context():
    original = build_prompt(EVIDENCE)
    messages = build_repair_prompt(original, "sorry I cannot answer that")
    assert messages[:2] == original
    assert messages[2] == {"role": "assistant", "content": "sorry I cannot answer that"}
    assert "JSON" in messages[3]["content"]


def test_call_llm_rejects_null_content(monkeypatch):
    def fake_post(url, *, json, timeout, headers):
        return _resp(200, {"choices": [{"message": {"content": None}}]})

    monkeypatch.setattr("app.ai.llm_client._http_post", fake_post)
    monkeypatch.setattr("app.ai.llm_client.settings", type("S", (), {
        "openrouter_api_key": "k", "openrouter_model": "m",
        "openrouter_base_url": "https://example.invalid/v1"})())
    with pytest.raises(LLMError):
        call_llm([], deadline=time.monotonic() + 120)


def test_call_llm_wraps_connect_error(monkeypatch):
    def fake_post(url, *, json, timeout, headers):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr("app.ai.llm_client._http_post", fake_post)
    monkeypatch.setattr("app.ai.llm_client.settings", type("S", (), {
        "openrouter_api_key": "k", "openrouter_model": "m",
        "openrouter_base_url": "https://example.invalid/v1"})())
    with pytest.raises(LLMError):
        call_llm([], deadline=time.monotonic() + 120)


def test_call_llm_attempt_hard_stopped_at_deadline(monkeypatch):
    def fake_post(url, *, json, timeout, headers):
        time.sleep(3)
        return _resp(200, {"choices": [{"message": {"content": "late"}}]})

    monkeypatch.setattr("app.ai.llm_client._http_post", fake_post)
    monkeypatch.setattr("app.ai.llm_client.settings", type("S", (), {
        "openrouter_api_key": "k", "openrouter_model": "m",
        "openrouter_base_url": "https://example.invalid/v1"})())
    started = time.monotonic()
    with pytest.raises(LLMError):
        call_llm([], deadline=time.monotonic() + 0.4)
    assert time.monotonic() - started < 2.0
