"""AI Provider Management for Groq and Gemini with fallback, backoff, and consent."""

import asyncio
import json
import random
import re
from dataclasses import dataclass, field
from typing import Any

import httpx
from backend.app.config import Settings
from backend.app.security import redact_secrets


class AIProviderError(RuntimeError):
    """Raised when an AI provider call fails or returns invalid/truncated output."""


class ConsentRequiredError(PermissionError):
    """Raised when external AI transmission is attempted without user consent."""


@dataclass
class ProviderCallResult:
    provider: str
    model: str
    data: dict[str, Any]
    raw_text: str = ""
    fallback_used: bool = False
    warnings: list[str] = field(default_factory=list)


def _extract_json_from_text(text: str) -> dict[str, Any]:
    """Parse JSON object from model response, stripping markdown code fences if present."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
        if not isinstance(parsed, dict):
            raise AIProviderError("Model output JSON must be an object.")
        return parsed
    except json.JSONDecodeError as exc:
        # Attempt to locate outermost JSON object
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(cleaned[start : end + 1])
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass
        raise AIProviderError(f"Invalid or truncated JSON response: {exc}") from exc


class AIProviderManager:
    """Manages Groq and Gemini API calls with bounded retries, backoff, and fallback."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def has_configured_provider(self) -> bool:
        return bool(self.settings.groq_api_key.strip() or self.settings.gemini_api_key.strip())

    def get_provider_status(
        self,
        groq_model: str | None = None,
        gemini_model: str | None = None,
    ) -> dict[str, Any]:
        return {
            "groq": {
                "configured": bool(self.settings.groq_api_key.strip()),
                "model": groq_model or self.settings.groq_model,
            },
            "gemini": {
                "configured": bool(self.settings.gemini_api_key.strip()),
                "model": gemini_model or self.settings.gemini_model,
            },
        }

    async def verify_provider(
        self,
        provider: str,
        model_override: str | None = None,
    ) -> dict[str, Any]:
        """Perform live connectivity check against Groq or Gemini."""
        if provider == "groq":
            if not self.settings.groq_api_key.strip():
                return {
                    "provider": "groq",
                    "ok": False,
                    "model": model_override or self.settings.groq_model,
                    "message": "GROQ_API_KEY is not configured.",
                }
            model = model_override or self.settings.groq_model
            try:
                res = await self._call_groq(
                    system_prompt="Reply with valid JSON: {\"status\": \"ok\"}",
                    user_prompt="Ping",
                    model=model,
                )
                return {"provider": "groq", "ok": True, "model": model, "message": "Connected", "data": res}
            except Exception as exc:
                return {
                    "provider": "groq",
                    "ok": False,
                    "model": model,
                    "message": redact_secrets(str(exc)),
                }

        if provider == "gemini":
            if not self.settings.gemini_api_key.strip():
                return {
                    "provider": "gemini",
                    "ok": False,
                    "model": model_override or self.settings.gemini_model,
                    "message": "GEMINI_API_KEY is not configured.",
                }
            model = model_override or self.settings.gemini_model
            try:
                res = await self._call_gemini(
                    system_prompt="Reply with valid JSON: {\"status\": \"ok\"}",
                    user_prompt="Ping",
                    model=model,
                )
                return {"provider": "gemini", "ok": True, "model": model, "message": "Connected", "data": res}
            except Exception as exc:
                return {
                    "provider": "gemini",
                    "ok": False,
                    "model": model,
                    "message": redact_secrets(str(exc)),
                }

        return {"provider": provider, "ok": False, "model": "", "message": f"Unknown provider: {provider}"}

    async def generate_structured_json(
        self,
        system_prompt: str,
        user_prompt: str,
        consent_granted: bool,
        preferred_provider: str | None = None,
        groq_model: str | None = None,
        gemini_model: str | None = None,
    ) -> ProviderCallResult:
        """Call preferred provider with automatic fallback to secondary provider."""
        if not consent_granted:
            raise ConsentRequiredError(
                "External AI transmission requires explicit user consent in Settings."
            )

        primary = (preferred_provider or self.settings.default_provider or "groq").lower()
        order = ["groq", "gemini"] if primary == "groq" else ["gemini", "groq"]

        warnings: list[str] = []
        last_error: Exception | None = None

        for idx, prov in enumerate(order):
            api_key = (
                self.settings.groq_api_key.strip()
                if prov == "groq"
                else self.settings.gemini_api_key.strip()
            )
            if not api_key:
                warnings.append(f"Provider '{prov}' skipped: API key not configured.")
                continue

            model = (
                (groq_model or self.settings.groq_model)
                if prov == "groq"
                else (gemini_model or self.settings.gemini_model)
            )
            try:
                if prov == "groq":
                    data, raw = await self._retry_with_backoff(
                        lambda m=model: self._call_groq(system_prompt, user_prompt, m)
                    )
                else:
                    data, raw = await self._retry_with_backoff(
                        lambda m=model: self._call_gemini(system_prompt, user_prompt, m)
                    )
                return ProviderCallResult(
                    provider=prov,
                    model=model,
                    data=data,
                    raw_text=raw,
                    fallback_used=(idx > 0),
                    warnings=warnings,
                )
            except Exception as exc:
                safe_msg = redact_secrets(str(exc))
                warnings.append(f"Provider '{prov}' failed: {safe_msg}")
                last_error = exc

        raise AIProviderError(
            redact_secrets(str(last_error)) if last_error else "No AI providers are configured."
        )

    async def _retry_with_backoff(self, coro_factory: Any) -> tuple[dict[str, Any], str]:
        max_retries = max(1, self.settings.ai_max_retries)
        last_exc: Exception | None = None
        for attempt in range(max_retries):
            try:
                return await coro_factory()
            except httpx.HTTPStatusError as exc:
                last_exc = exc
                status = exc.response.status_code
                if status in (429, 500, 502, 503, 504) and attempt < max_retries - 1:
                    retry_after = exc.response.headers.get("Retry-After")
                    if retry_after and retry_after.isdigit():
                        delay = min(float(retry_after), 15.0)
                    else:
                        delay = min((2**attempt) + random.uniform(0.1, 0.7), 12.0)
                    await asyncio.sleep(delay)
                    continue
                raise AIProviderError(
                    f"HTTP {status} from provider: {redact_secrets(exc.response.text[:300])}"
                ) from exc
            except (httpx.TimeoutException, httpx.RequestError, AIProviderError) as exc:
                last_exc = exc
                if attempt < max_retries - 1:
                    delay = min((2**attempt) + random.uniform(0.1, 0.5), 10.0)
                    await asyncio.sleep(delay)
                    continue
                raise AIProviderError(redact_secrets(str(exc))) from exc
        raise AIProviderError(redact_secrets(str(last_exc or "Unknown AI provider failure")))

    async def _call_groq(
        self, system_prompt: str, user_prompt: str, model: str
    ) -> tuple[dict[str, Any], str]:
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.groq_api_key.strip()}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        async with httpx.AsyncClient(timeout=self.settings.ai_timeout_seconds) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            body = resp.json()

        choices = body.get("choices") or []
        if not choices:
            raise AIProviderError("Groq returned empty choices.")
        choice = choices[0]
        if choice.get("finish_reason") == "length":
            raise AIProviderError("Groq response was truncated (finish_reason=length).")
        content = choice.get("message", {}).get("content", "")
        return _extract_json_from_text(content), content

    async def _call_gemini(
        self, system_prompt: str, user_prompt: str, model: str
    ) -> tuple[dict[str, Any], str]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        params = {"key": self.settings.gemini_api_key.strip()}
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
            },
        }
        async with httpx.AsyncClient(timeout=self.settings.ai_timeout_seconds) as client:
            resp = await client.post(url, params=params, json=payload)
            resp.raise_for_status()
            body = resp.json()

        candidates = body.get("candidates") or []
        if not candidates:
            raise AIProviderError("Gemini returned empty candidates.")
        cand = candidates[0]
        if cand.get("finishReason") == "MAX_TOKENS":
            raise AIProviderError("Gemini response was truncated (finishReason=MAX_TOKENS).")
        parts = cand.get("content", {}).get("parts") or []
        content = "".join(p.get("text", "") for p in parts)
        return _extract_json_from_text(content), content
