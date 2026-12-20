"""Logs Collector: fetch concise logs for failed pods."""

from loguru import logger

from app.kubernetes.kubectl import run_kubectl

FOCUS_KEYWORDS = [
    "exception",
    "error",
    "failed",
    "failure",
    "fatal",
    "connection refused",
    "timeout",
    "timed out",
    "refused",
    "denied",
    "cannot",
    "unable",
    "missing",
    "undefined",
    "not found",
    "env",
    "image",
    "panic",
]

RAW_TAIL_LINES = 100
MAX_LINES_PER_POD = 30
MIN_FALLBACK_LINES = 10


def _focus_lines(lines: list[str]) -> list[str]:
    return [
        line
        for line in lines
        if any(keyword in line.lower() for keyword in FOCUS_KEYWORDS)
    ][:MAX_LINES_PER_POD]


def collect_logs(problematic_pods: list[dict], context: str | None = None) -> dict:
    """Fetch short logs for each problematic pod, focused on failure signals."""
    logger.info(f"Logs collector: checking {len(problematic_pods)} problematic pod(s)")
    collected: dict = {}
    for pod in problematic_pods:
        name = pod.get("name", "")
        namespace = pod.get("namespace", "")
        key = f"{namespace}/{name}"
        result = run_kubectl(
            ["logs", "-n", namespace, name, f"--tail={RAW_TAIL_LINES}", "--all-containers=true"],
            context=context,
        )
        if not result.success:
            collected[key] = {"status": "unavailable", "error": result.stderr.strip(), "lines": []}
            continue
        all_lines = [line for line in result.stdout.splitlines() if line.strip()]
        focused = _focus_lines(all_lines)
        lines = focused if focused else all_lines[-MIN_FALLBACK_LINES:]
        collected[key] = {"status": "collected", "lines": lines}
    return collected
