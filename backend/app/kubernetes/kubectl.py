"""Safe wrapper around kubectl subprocess calls."""

import json
import os
import subprocess
from dataclasses import dataclass

from loguru import logger

from app.core.config import settings


@dataclass
class KubectlResult:
    command: str
    exit_code: int
    stdout: str
    stderr: str
    success: bool


def run_kubectl(args: list[str], timeout: int = 30, context: str | None = None) -> KubectlResult:
    """Run a kubectl command and return structured output. Never raises.

    context: optional kubeconfig context name, passed as --context.
    """
    full_args = [*args]
    if context:
        full_args = [*full_args, "--context", context]
    command = " ".join(["kubectl", *full_args])
    env = os.environ.copy()
    if settings.kubeconfig_path:
        env["KUBECONFIG"] = settings.kubeconfig_path

    logger.info(f"kubectl: {command}")
    try:
        proc = subprocess.run(
            ["kubectl", *full_args],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
    except FileNotFoundError:
        logger.error("kubectl binary not found on PATH")
        return KubectlResult(command, 127, "", "kubectl not found on PATH", False)
    except subprocess.TimeoutExpired:
        logger.warning(f"kubectl timed out after {timeout}s: {command}")
        return KubectlResult(command, 124, "", f"timed out after {timeout}s", False)

    success = proc.returncode == 0
    if not success:
        logger.warning(f"kubectl failed ({proc.returncode}): {command} -> {proc.stderr.strip()}")
    return KubectlResult(command, proc.returncode, proc.stdout, proc.stderr, success)


def run_kubectl_json(args: list[str], context: str | None = None) -> dict:
    """Run kubectl expecting JSON output. Returns {} and logs on failure."""
    result = run_kubectl([*args, "-o", "json"], context=context)
    if not result.success:
        return {}
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        logger.error(f"kubectl returned invalid JSON: {result.command}")
        return {}
