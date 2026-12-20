"""Cluster list: kubeconfig contexts available for investigation."""

from fastapi import APIRouter, Header, HTTPException
from loguru import logger

from app.kubernetes.kubectl import run_kubectl
from app.services.insforge import verify_token

router = APIRouter()


def current_context() -> str | None:
    result = run_kubectl(["config", "current-context"])
    if not result.success:
        return None
    return result.stdout.strip() or None


@router.get("/clusters")
def list_clusters(authorization: str | None = Header(default=None)) -> dict:
    token = authorization.removeprefix("Bearer ").strip() if authorization else None
    if not token:
        raise HTTPException(status_code=401, detail="authentication required")
    if not verify_token(token):
        raise HTTPException(status_code=401, detail="invalid or expired token")

    result = run_kubectl(["config", "view", "-o", "json"])
    if not result.success:
        logger.error(f"Could not list kubeconfig contexts: {result.stderr.strip()}")
        raise HTTPException(
            status_code=502,
            detail=(
                "Unable to read kubeconfig.\n\nPlease verify:\n"
                "- kubeconfig path\n- cluster access\n- kubectl permissions"
            ),
        )

    import json

    try:
        contexts = json.loads(result.stdout).get("contexts", [])
    except (json.JSONDecodeError, AttributeError) as exc:
        raise HTTPException(status_code=502, detail="kubeconfig could not be parsed") from exc

    active = current_context()
    clusters = [
        {
            "name": item.get("name", ""),
            "is_current": item.get("name") == active,
        }
        for item in contexts
        if item.get("name")
    ]
    return {"clusters": clusters, "current": active}
