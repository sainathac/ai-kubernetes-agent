import time
from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from loguru import logger
from pydantic import BaseModel

from app.ai.diagnosis import parse_diagnosis
from app.ai.llm_client import LLMError, call_llm
from app.ai.prompt_builder import build_prompt, build_repair_prompt
from app.kubernetes.investigation_service import run_investigation
from app.services.insforge import patch_investigation, verify_token

router = APIRouter()

LLM_BUDGET_SECONDS = 120.0


class InvestigateRequest(BaseModel):
    investigation_id: Optional[str] = None
    context: Optional[str] = None


def _no_evidence(evidence: dict) -> bool:
    """True when every section is empty or only carries an error."""
    if not evidence:
        return True
    for value in evidence.values():
        if not isinstance(value, dict):
            return False
        if value and set(value) != {"error"}:
            return False
    return True


def _namespace_from(evidence: dict) -> str | None:
    pods = evidence.get("pods") or {}
    for pod in pods.get("problematic_pods") or []:
        if pod.get("namespace"):
            return pod["namespace"]
    return None


def _safe_patch(investigation_id: str | None, fields: dict) -> None:
    """Best-effort row update; progress/history writes never break the run."""
    if not investigation_id:
        return
    try:
        patch_investigation(investigation_id, fields)
    except Exception:  # noqa: BLE001 - even a misbehaving client must not kill the run
        logger.warning(f"Investigation patch failed for fields={list(fields)}")


@router.post("/investigate")
def investigate(
    request: Optional[InvestigateRequest] = None,
    authorization: Optional[str] = Header(default=None),
) -> dict:
    token = authorization.removeprefix("Bearer ").strip() if authorization else None
    if not token:
        raise HTTPException(status_code=401, detail="authentication required")
    user_id = verify_token(token)
    if not user_id:
        raise HTTPException(status_code=401, detail="invalid or expired token")

    investigation_id = request.investigation_id if request else None
    context = request.context if request else None

    def on_step(label: str) -> None:
        _safe_patch(investigation_id, {"progress_step": label})

    try:
        evidence = run_investigation(on_step=on_step, context=context)
    except Exception as exc:  # noqa: BLE001 - surface unexpected failures as HTTP 500
        logger.exception("Investigation failed")
        if investigation_id:
            _safe_patch(investigation_id, {"status": "failed", "error": str(exc)[:500]})
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if _no_evidence(evidence):
        logger.warning("No evidence collected; skipping LLM call")
        if investigation_id:
            _safe_patch(investigation_id, {"status": "failed", "error": "no evidence collected"})
        raise HTTPException(
            status_code=502,
            detail=(
                "Unable to connect to Kubernetes cluster.\n\nPlease verify:\n"
                "- kubeconfig path\n- cluster access\n- kubectl permissions"
            ),
        )

    deadline = time.monotonic() + LLM_BUDGET_SECONDS
    try:
        on_step("AI Reasoning")
        messages = build_prompt(evidence)
        reply = call_llm(messages, deadline=deadline)
        try:
            diagnosis = parse_diagnosis(reply)
        except ValueError:
            logger.warning("LLM reply unparseable; attempting one repair call")
            reply = call_llm(build_repair_prompt(messages, reply), deadline=deadline)
            diagnosis = parse_diagnosis(reply)
    except LLMError as exc:
        logger.error(f"LLM failure: {exc}")
        if investigation_id:
            _safe_patch(investigation_id, {"status": "failed", "error": str(exc), "evidence": evidence})
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        logger.error(f"Diagnosis parse failed after repair: {exc}")
        if investigation_id:
            _safe_patch(investigation_id, {"status": "failed", "error": "unusable diagnosis", "evidence": evidence})
        raise HTTPException(status_code=502, detail="LLM returned an unusable diagnosis") from exc

    on_step("Root Cause Found")
    if investigation_id:
        _safe_patch(investigation_id, {
            "status": "success",
            "progress_step": None,
            "root_cause": diagnosis.root_cause,
            "explanation": diagnosis.explanation,
            "fix": diagnosis.fix,
            "kubectl_command": diagnosis.kubectl_command,
            "prevention": diagnosis.prevention,
            "confidence": diagnosis.confidence,
            "namespace": _namespace_from(evidence),
            "evidence": evidence,
        })

    return {"status": "success", "diagnosis": diagnosis.model_dump()}
