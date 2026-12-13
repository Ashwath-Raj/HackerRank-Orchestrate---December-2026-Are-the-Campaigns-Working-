"""Modular, fail-closed Google GenAI client with caching, retries, and usage accounting."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class GeminiError(RuntimeError):
    """Base error for Gemini client failures."""


class GeminiConfigurationError(GeminiError):
    """Raised when API key, model, or SDK configuration is missing or invalid."""


class GeminiAuthError(GeminiError):
    """Raised on authentication/authorization failures."""


class GeminiRateLimitError(GeminiError):
    """Raised when rate limits or quota are exhausted after bounded retries."""


class GeminiTimeoutError(GeminiError):
    """Raised when a request times out after bounded retries."""


class GeminiResponseError(GeminiError):
    """Raised when the SDK returns an empty or malformed response."""


def _read_dotenv_fallback(dotenv_path: Path = Path(".env")) -> dict[str, str]:
    """Read key=value pairs from .env without mutating os.environ or logging values."""
    if not dotenv_path.is_file():
        return {}
    out: dict[str, str] = {}
    for line in dotenv_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        k, v = stripped.split("=", 1)
        key = k.strip()
        val = v.strip().strip('"').strip("'")
        if key and val:
            out[key] = val
    return out


def resolve_gemini_config(dotenv_path: Path | None = None) -> tuple[str, str]:
    """Resolve (api_key, model) from environment or optional .env without exposing secrets."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "").strip()
    if (not api_key or not model) and dotenv_path is not None:
        env_map = _read_dotenv_fallback(dotenv_path)
        api_key = api_key or env_map.get("GEMINI_API_KEY", "")
        model = model or env_map.get("GEMINI_MODEL", "")
    if not api_key:
        raise GeminiConfigurationError("GEMINI_API_KEY is not configured")
    if not model:
        raise GeminiConfigurationError("GEMINI_MODEL is not configured")
    return api_key, model


@dataclass
class UsageTracker:
    """Accurate accounting for Gemini API calls, cache hits, tokens, and deterministic ops."""

    provider: str = "none"
    model: str | None = None
    enabled: bool = False
    successful_requests: int = 0
    failed_requests: int = 0
    cache_hits: int = 0
    retry_count: int = 0
    analyzed_cases: int = 0
    input_tokens: int | None = 0
    output_tokens: int | None = 0
    thoughts_tokens: int | None = 0
    total_tokens: int | None = 0
    estimated_cost_usd: float | None = None
    duration_seconds: float = 0.0
    deterministic_operations: int = 0
    errors: list[str] = field(default_factory=list)

    def record_tokens(self, inp: int | None, out: int | None, thoughts: int | None, tot: int | None) -> None:
        if inp is None or out is None or tot is None:
            self.input_tokens = None
            self.output_tokens = None
            self.thoughts_tokens = None if thoughts is None else self.thoughts_tokens
            self.total_tokens = None
            return
        if self.input_tokens is not None:
            self.input_tokens += inp
        if self.output_tokens is not None:
            self.output_tokens += out
        if thoughts is None:
            self.thoughts_tokens = None
        elif self.thoughts_tokens is not None:
            self.thoughts_tokens += thoughts
        if self.total_tokens is not None:
            self.total_tokens += tot

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "enabled": self.enabled,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "cache_hits": self.cache_hits,
            "retry_count": self.retry_count,
            "analyzed_cases": self.analyzed_cases,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "thoughts_tokens": self.thoughts_tokens,
            "total_tokens": self.total_tokens,
            "estimated_cost_usd": self.estimated_cost_usd,
            "duration_seconds": round(self.duration_seconds, 4),
            "deterministic_operations": self.deterministic_operations,
            "errors": list(self.errors),
        }


@dataclass(frozen=True, slots=True)
class GeminiCallResult:
    text: str
    model: str
    cached: bool
    input_tokens: int | None
    output_tokens: int | None
    thoughts_tokens: int | None
    total_tokens: int | None


class GeminiClient:
    """Bounded, cached Google GenAI client using google-genai SDK."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        cache_path: Path,
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        sdk_client: Any = None,
    ) -> None:
        if not api_key:
            raise GeminiConfigurationError("GEMINI_API_KEY is required")
        if not model:
            raise GeminiConfigurationError("GEMINI_MODEL is required")
        self.model = model
        self.cache_path = cache_path
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._api_key = api_key
        self._sdk_client = sdk_client

    def _get_sdk_client(self) -> Any:
        if self._sdk_client is not None:
            return self._sdk_client
        try:
            from google import genai
        except ImportError as exc:
            raise GeminiConfigurationError("google-genai package is not installed") from exc
        self._sdk_client = genai.Client(
            api_key=self._api_key,
            http_options={"timeout": int(self.timeout_seconds * 1000)},
        )
        return self._sdk_client

    @staticmethod
    def _cache_key(model: str, prompt_version: str, prompt_text: str, schema: dict[str, Any] | None) -> str:
        payload = json.dumps(
            {"model": model, "version": prompt_version, "prompt": prompt_text, "schema": schema},
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _init_cache(self, conn: sqlite3.Connection) -> None:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS gemini_cache "
            "(hash TEXT PRIMARY KEY, model TEXT, response TEXT, input_tokens INTEGER, output_tokens INTEGER, thoughts_tokens INTEGER, total_tokens INTEGER)"
        )
        cols = {row[1] for row in conn.execute("PRAGMA table_info(gemini_cache)").fetchall()}
        if "thoughts_tokens" not in cols:
            conn.execute("ALTER TABLE gemini_cache ADD COLUMN thoughts_tokens INTEGER")

    def generate_json(
        self,
        *,
        prompt: str,
        prompt_version: str,
        response_schema: dict[str, Any] | None = None,
        tracker: UsageTracker | None = None,
        use_cache: bool = True,
    ) -> GeminiCallResult:
        digest = self._cache_key(self.model, prompt_version, prompt, response_schema)
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.cache_path)
        try:
            self._init_cache(conn)
            if use_cache:
                row = conn.execute(
                    "SELECT response, model, input_tokens, output_tokens, thoughts_tokens, total_tokens FROM gemini_cache WHERE hash = ?",
                    (digest,),
                ).fetchone()
                if row is not None:
                    if tracker is not None:
                        tracker.cache_hits += 1
                    return GeminiCallResult(
                        text=row[0],
                        model=row[1] or self.model,
                        cached=True,
                        input_tokens=row[2],
                        output_tokens=row[3],
                        thoughts_tokens=row[4],
                        total_tokens=row[5],
                    )

            client = self._get_sdk_client()
            config: dict[str, Any] = {"response_mime_type": "application/json", "temperature": 0.0}
            if response_schema is not None:
                config["response_schema"] = response_schema

            start = time.monotonic()
            last_exc: Exception | None = None
            for attempt in range(self.max_retries + 1):
                try:
                    resp = client.models.generate_content(
                        model=self.model,
                        contents=prompt,
                        config=config,
                    )
                    text = getattr(resp, "text", None)
                    if not isinstance(text, str) or not text.strip():
                        raise GeminiResponseError("empty response from Gemini SDK")
                    usage = getattr(resp, "usage_metadata", None)
                    inp = getattr(usage, "prompt_token_count", None) if usage is not None else None
                    out = getattr(usage, "candidates_token_count", None) if usage is not None else None
                    thoughts = getattr(usage, "thoughts_token_count", None) if usage is not None else None
                    tot = getattr(usage, "total_token_count", None) if usage is not None else None

                    conn.execute(
                        "INSERT OR REPLACE INTO gemini_cache VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (digest, self.model, text, inp, out, thoughts, tot),
                    )
                    conn.commit()
                    if tracker is not None:
                        tracker.successful_requests += 1
                        tracker.duration_seconds += time.monotonic() - start
                        tracker.record_tokens(inp, out, thoughts, tot)
                    return GeminiCallResult(
                        text=text,
                        model=self.model,
                        cached=False,
                        input_tokens=inp,
                        output_tokens=out,
                        thoughts_tokens=thoughts,
                        total_tokens=tot,
                    )
                except Exception as exc:
                    last_exc = exc
                    msg = str(exc).lower()
                    if any(tok in msg for tok in ("401", "403", "api key not valid", "permission_denied", "unauthenticated")):
                        if tracker is not None:
                            tracker.failed_requests += 1
                            tracker.duration_seconds += time.monotonic() - start
                            tracker.errors.append(f"auth_error: {type(exc).__name__}")
                        raise GeminiAuthError("Gemini authentication/authorization failed") from exc
                    if isinstance(exc, GeminiResponseError):
                        if tracker is not None:
                            tracker.failed_requests += 1
                            tracker.duration_seconds += time.monotonic() - start
                            tracker.errors.append(f"response_error: {exc}")
                        raise
                    is_rate = "429" in msg or "rate" in msg or "quota" in msg or "resource_exhausted" in msg
                    is_timeout = "timeout" in msg or "timed out" in msg or isinstance(exc, TimeoutError)
                    if attempt < self.max_retries:
                        if tracker is not None:
                            tracker.retry_count += 1
                        time.sleep(0.25 * (2**attempt))
                        continue
                    if tracker is not None:
                        tracker.failed_requests += 1
                        tracker.duration_seconds += time.monotonic() - start
                        tracker.errors.append(f"{type(exc).__name__}")
                    if is_rate:
                        raise GeminiRateLimitError("Gemini rate limit/quota exhausted") from exc
                    if is_timeout:
                        raise GeminiTimeoutError("Gemini request timed out") from exc
                    raise GeminiError(f"Gemini request failed: {type(exc).__name__}") from exc
            raise GeminiError(f"Gemini request failed: {type(last_exc).__name__}")
        finally:
            conn.close()
