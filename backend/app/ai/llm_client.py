"""LLM Client: single budgeted chat-completions call with one retry."""

import concurrent.futures
import time

import httpx
from loguru import logger

from app.core.config import settings

ATTEMPT_TIMEOUT = 60.0


class LLMError(Exception):
    """A safe-to-surface LLM failure; never carries secrets."""


def _http_post(url: str, *, json: dict, timeout: float, headers: dict) -> httpx.Response:
    return httpx.post(url, json=json, timeout=timeout, headers=headers)


def call_llm(messages: list[dict], *, deadline: float) -> str:
    """POST messages to the chat-completions endpoint; return assistant text.

    Budget: 60s per attempt, at most one retry (429/5xx/timeout) and only if
    at least 60s of `deadline` (time.monotonic() seconds) remains.
    """
    if not settings.openrouter_api_key:
        raise LLMError("OPENROUTER_API_KEY is not set")

    url = f"{settings.openrouter_base_url.rstrip('/')}/chat/completions"
    payload = {"model": settings.openrouter_model, "messages": messages}
    headers = {"Authorization": f"Bearer {settings.openrouter_api_key}"}
    attempt = 0

    while True:
        attempt += 1
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise LLMError("LLM time budget exceeded")
        timeout = min(ATTEMPT_TIMEOUT, remaining)
        started = time.monotonic()
        # Run the request in a worker thread so the deadline is a hard wall-clock
        # stop: httpx timeouts are per-operation (inactivity-based) and cannot
        # bound a slow-drip response on their own.
        executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        future = executor.submit(_http_post, url, json=payload, timeout=timeout, headers=headers)
        try:
            response = future.result(timeout=remaining)
        except concurrent.futures.TimeoutError:
            logger.warning(f"LLM attempt {attempt} hard-stopped at deadline")
            if attempt == 1 and time.monotonic() + ATTEMPT_TIMEOUT <= deadline:
                continue
            raise LLMError("LLM time budget exceeded") from None
        except httpx.TimeoutException:
            logger.warning(f"LLM attempt {attempt} timed out after {timeout:.0f}s")
            if attempt == 1 and time.monotonic() + ATTEMPT_TIMEOUT <= deadline:
                continue
            raise LLMError("LLM request timed out") from None
        except httpx.RequestError:
            logger.warning(f"LLM attempt {attempt} could not reach endpoint")
            raise LLMError("could not reach the LLM endpoint") from None
        finally:
            executor.shutdown(wait=False)
        latency = time.monotonic() - started
        logger.info(f"LLM attempt {attempt}: status={response.status_code} latency={latency:.2f}s")

        if response.status_code == 200:
            try:
                content = response.json()["choices"][0]["message"]["content"]
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise LLMError("LLM returned an unexpected response shape") from exc
            if not isinstance(content, str):
                raise LLMError("LLM returned a non-text reply")
            return content

        retryable = response.status_code == 429 or response.status_code >= 500
        if retryable and attempt == 1 and time.monotonic() + ATTEMPT_TIMEOUT <= deadline:
            continue
        if retryable:
            raise LLMError(f"LLM request failed with status {response.status_code}")
        raise LLMError(f"LLM request rejected with status {response.status_code}")
