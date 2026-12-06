"""Where a reply comes from.

The branch engine in `mock_ai` is deterministic and offline, which makes it the
right default for tests, the emulator and the APK. It is not creative, though:
every answer is one of a few written lines, so anything the table does not
anticipate comes out as a deflection. This module is the other channel — a real
language model, reached over HTTP, so the reply can be composed instead of
looked up.

Two wire formats, because the product must not care which vendor it talks to:

- **anthropic** — `POST {base}/v1/messages`, SSE deltas as
  `content_block_delta`/`text_delta`.
- **openai** — `POST {base}/chat/completions`, SSE deltas as
  `choices[0].delta.content`.

Both are plain `urllib`. The backend has no SDK dependency on purpose: it runs
inside an Android APK through Chaquopy, where adding a heavy client would change
the build for no benefit. The surface used here is three fields wide.

`WITHYOU_LLM=auto` (the default) means "use a model when a key is configured".
Nothing about the rest of the app changes when there is none: `provider()`
returns None and the caller falls back to the deterministic engine.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Iterator

ANTHROPIC_VERSION = "2023-06-01"

# Reply length. A companion speaks in a few sentences; this is a ceiling, not a
# target, and it keeps one bad turn from costing a page of tokens.
DEFAULT_MAX_TOKENS = 320
CALL_MAX_TOKENS = 160


class LLMError(Exception):
    """The provider answered, but not with a usable reply."""


class LLMUnavailable(LLMError):
    """No provider is configured. Not an error, just the offline channel."""


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def choice() -> str:
    return _env("WITHYOU_LLM", "auto").lower() or "auto"


def _infer_provider() -> str:
    explicit = _env("WITHYOU_LLM_PROVIDER").lower()
    if explicit in ("anthropic", "openai"):
        return explicit
    # A gateway configured the Anthropic way is the common case here; otherwise
    # fall back to the OpenAI shape, which most relays implement.
    if _env("ANTHROPIC_AUTH_TOKEN") or _env("ANTHROPIC_API_KEY"):
        return "anthropic"
    return "openai"


def _credential(provider: str) -> str:
    key = _env("WITHYOU_LLM_API_KEY")
    if key:
        return key
    if provider == "anthropic":
        return _env("ANTHROPIC_AUTH_TOKEN") or _env("ANTHROPIC_API_KEY")
    return _env("OPENAI_API_KEY") or _env("WITHYOU_OPENAI_API_KEY")


def _base_url(provider: str) -> str:
    explicit = _env("WITHYOU_LLM_BASE_URL")
    if explicit:
        return explicit.rstrip("/")
    if provider == "anthropic":
        return _env("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
    return _env("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")


def _model(provider: str, light: bool) -> str:
    """Standard and light tiers, matching billing.reply_profile.

    `light` is the soft-cap downgrade, not a user choice: past the daily
    allowance the reply still happens, from a cheaper model.
    """
    if light:
        explicit = _env("WITHYOU_LLM_MODEL_LIGHT") or _env("WITHYOU_LLM_MODEL")
        if explicit:
            return explicit
        return "claude-haiku-5-5" if provider == "anthropic" else "gpt-4o-mini"
    explicit = _env("WITHYOU_LLM_MODEL")
    if explicit:
        return explicit
    return "claude-opus-5-5" if provider == "anthropic" else "gpt-4o-mini"


def _effort() -> str:
    return _env("WITHYOU_LLM_EFFORT", "low").lower()


def _timeout() -> float:
    try:
        return float(_env("WITHYOU_LLM_TIMEOUT", "30"))
    except ValueError:
        return 30.0


class _Response:
    """A tiny wrapper so tests can stand in for `urlopen`."""

    def __init__(self, handle: Any) -> None:
        self._handle = handle

    def __enter__(self) -> Any:
        return self._handle

    def __exit__(self, *exc: Any) -> None:
        close = getattr(self._handle, "close", None)
        if close:
            close()


def _request(url: str, body: dict[str, Any], headers: dict[str, str],
             timeout: float) -> Any:
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), headers=headers, method="POST")
    return urllib.request.urlopen(req, timeout=timeout)


class Provider:
    """One vendor, one model, two entry points: whole reply and delta stream."""

    name = "base"

    def __init__(self, provider: str, light: bool = False) -> None:
        self.kind = provider
        self.model = _model(provider, light)
        self.key = _credential(provider)
        self.base = _base_url(provider)
        self.label = f"{provider}:{self.model}"
        self.last_usage: dict[str, Any] = {}

    # ------------------------------------------------------------ headers

    def _headers(self, stream: bool) -> dict[str, str]:
        common = {"Content-Type": "application/json",
                  "User-Agent": "withyou-llm/2.6"}
        if stream:
            common["Accept"] = "text/event-stream"
        if self.kind == "anthropic":
            # A gateway accepts either shape; an API key wants x-api-key and an
            # OAuth token wants the bearer form. Sending both is harmless and
            # means one code path works with both.
            common["anthropic-version"] = ANTHROPIC_VERSION
            if self.key:
                common["x-api-key"] = self.key
                common["Authorization"] = f"Bearer {self.key}"
            return common
        if self.key:
            common["Authorization"] = f"Bearer {self.key}"
        return common

    # -------------------------------------------------------------- body

    def _body(self, system: str, messages: list[dict[str, Any]],
              max_tokens: int, stream: bool) -> dict[str, Any]:
        if self.kind == "anthropic":
            body: dict[str, Any] = {
                "model": self.model,
                "max_tokens": max_tokens,
                "system": system,
                "messages": messages,
            }
            if stream:
                body["stream"] = True
            effort = _effort()
            if effort and effort != "none":
                # `effort` is a Claude instruction; a gateway relaying another
                # model may reject it, and `_post_with_fallback` retries once
                # without it rather than failing the turn.
                body["output_config"] = {"effort": effort}
            return body
        return {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, *messages],
            "stream": stream,
        }

    def _url(self) -> str:
        if self.kind == "anthropic":
            return f"{self.base}/v1/messages"
        return f"{self.base}/chat/completions"

    def _post_with_fallback(self, body: dict[str, Any], timeout: float) -> Any:
        """POST once; if the gateway rejected `output_config`, drop it and retry.

        Some relays front non-Claude models and validate the body strictly. The
        retry is the difference between "the feature works on this gateway" and
        "the feature works on exactly one vendor".
        """
        try:
            return _request(self._url(), body, self._headers(False), timeout)
        except urllib.error.HTTPError as exc:
            if "output_config" in body and exc.code == 400:
                retry = {k: v for k, v in body.items() if k != "output_config"}
                return _request(self._url(), retry, self._headers(False), timeout)
            raise

    # -------------------------------------------------------------- complete

    def complete(self, system: str, messages: list[dict[str, Any]],
                 max_tokens: int = DEFAULT_MAX_TOKENS) -> tuple[str, dict[str, Any]]:
        body = self._body(system, messages, max_tokens, stream=False)
        try:
            with _Response(self._post_with_fallback(body, _timeout())) as res:
                payload = json.loads(res.read().decode("utf-8", "replace") or "{}")
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError,
                OSError, ValueError) as exc:
            raise LLMError(_short(exc)) from exc
        self.last_usage = payload.get("usage") or {}
        if payload.get("stop_reason") == "refusal":
            raise LLMError("refused")
        text = _text_of(payload)
        if not text.strip():
            raise LLMError("empty reply")
        return text, self.last_usage

    # ---------------------------------------------------------------- stream

    def stream(self, system: str, messages: list[dict[str, Any]],
               max_tokens: int = DEFAULT_MAX_TOKENS) -> Iterator[str]:
        body = self._body(system, messages, max_tokens, stream=True)
        usage: dict[str, Any] = {}
        try:
            handle = _request(self._url(), body, self._headers(True), _timeout())
        except urllib.error.HTTPError as exc:
            if "output_config" in body and exc.code == 400:
                body = {k: v for k, v in body.items() if k != "output_config"}
                handle = _request(self._url(), body, self._headers(True), _timeout())
            else:
                raise LLMError(_short(exc)) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LLMError(_short(exc)) from exc
        try:
            for delta, chunk_usage in _parse_sse(handle):
                if chunk_usage:
                    usage.update({k: v for k, v in chunk_usage.items()
                                  if isinstance(v, (int, float))})
                if delta:
                    yield delta
        finally:
            self.last_usage = usage
            close = getattr(handle, "close", None)
            if close:
                close()


def _short(exc: BaseException) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        try:
            detail = exc.read().decode("utf-8", "replace")[:200]
        except Exception:
            detail = ""
        return f"HTTP {exc.code} {detail}".strip()
    return f"{type(exc).__name__}: {exc}"[:200]


def _text_of(payload: dict[str, Any]) -> str:
    if isinstance(payload.get("content"), list):
        return "".join(b.get("text", "") for b in payload["content"]
                       if isinstance(b, dict) and b.get("type") == "text")
    choices = payload.get("choices") or []
    if choices:
        message = choices[0].get("message") or {}
        content = message.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            return "".join(p.get("text", "") for p in content
                           if isinstance(p, dict))
    return ""


def _parse_sse(handle: Any) -> Iterator[tuple[str, dict[str, Any]]]:
    """Yield (text delta, usage fragment) from either vendor's event stream.

    Lines that are not JSON, keep-alives, `event:` names and `[DONE]` are
    skipped rather than raising: a relay that adds its own frames should not
    break the reply.
    """
    for raw in handle:
        if isinstance(raw, bytes):
            line = raw.decode("utf-8", "replace")
        else:
            line = str(raw)
        line = line.strip()
        if not line or line.startswith(":") or not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if not data or data == "[DONE]":
            if data == "[DONE]":
                return
            continue
        try:
            event = json.loads(data)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        kind = event.get("type")
        if kind == "error":
            message = (event.get("error") or {}).get("message") or "provider error"
            raise LLMError(str(message)[:200])
        if kind == "message_start":
            usage = (event.get("message") or {}).get("usage") or {}
            yield "", usage
            continue
        if kind == "content_block_delta":
            delta = event.get("delta") or {}
            if delta.get("type") == "text_delta":
                yield delta.get("text", ""), {}
            continue
        if kind == "message_delta":
            yield "", event.get("usage") or {}
            continue
        if kind == "message_stop":
            return
        choices = event.get("choices")
        if choices:
            choice0 = choices[0] if isinstance(choices[0], dict) else {}
            delta = choice0.get("delta") or {}
            text = delta.get("content")
            if isinstance(text, str) and text:
                yield text, {}
            if event.get("usage"):
                yield "", event["usage"]


# --------------------------------------------------------------- entry points

def provider(light: bool = False) -> Provider | None:
    """The configured model, or None to mean "use the deterministic engine"."""
    mode = choice()
    if mode in ("off", "none", "mock", "0", "false"):
        return None
    kind = _infer_provider()
    if not _credential(kind):
        return None
    return Provider(kind, light=light)


def capabilities() -> dict[str, Any]:
    """What the frontend and `/healthz` report, without ever leaking a key."""
    mode = choice()
    kind = _infer_provider()
    has_key = bool(_credential(kind))
    ready = mode not in ("off", "none", "mock", "0", "false") and has_key
    return {
        "mode": "cloud" if ready else "mock",
        "provider": kind if ready else None,
        "model": _model(kind, False) if ready else None,
        "light_model": _model(kind, True) if ready else None,
        "streaming": ready,
        "reason": None if ready else (
            "forced_mock" if mode in ("off", "none", "mock", "0", "false") else "no_key"),
    }
