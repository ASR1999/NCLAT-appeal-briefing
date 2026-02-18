from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Optional

from google import genai
from google.genai import errors as genai_errors

from .rate_limiter import TokenAwareRateLimiter

logger = logging.getLogger(__name__)

# Retryable error codes from Gemini
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class GeminiClient:
    """Wrapper around Google Gemini API with rate limiting, retry, and fallback."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash",
        fallback_model: Optional[str] = None,
        rpm: int = 10,
        tpm: int = 250_000,
        rpd: int = 250,
        max_retries: int = 6,
    ):
        self.client = genai.Client(api_key=api_key)
        self.model = model
        self.fallback_model = fallback_model
        self.max_retries = max_retries
        self.rate_limiter = TokenAwareRateLimiter(rpm=rpm, tpm=tpm, rpd=rpd)

    def _estimate_tokens(self, *texts: str) -> int:
        """Rough token estimate: ~4 chars per token + buffer."""
        total_chars = sum(len(t) for t in texts)
        return (total_chars // 4) + 5000

    async def _call_with_retry(
        self,
        model: str,
        contents: list,
        config: dict,
    ):
        """Call Gemini with manual retry logic for 503/429 errors.

        Retries with exponential backoff: 10s, 20s, 40s, 80s, 160s, 300s
        Falls back to fallback_model if primary model exhausts retries.
        """
        last_error = None

        for attempt in range(1, self.max_retries + 1):
            try:
                response = self.client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=config,
                )
                return response

            except genai_errors.ServerError as e:
                last_error = e
                wait = min(10 * (2 ** (attempt - 1)), 300)
                logger.warning(
                    "Gemini %s (attempt %d/%d): %s. Retrying in %ds...",
                    model,
                    attempt,
                    self.max_retries,
                    str(e)[:120],
                    wait,
                )
                await asyncio.sleep(wait)

            except genai_errors.ClientError as e:
                # 429 rate limit — wait longer
                if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                    last_error = e
                    wait = min(30 * (2 ** (attempt - 1)), 300)
                    logger.warning(
                        "Gemini rate limited (attempt %d/%d). Waiting %ds...",
                        attempt,
                        self.max_retries,
                        wait,
                    )
                    await asyncio.sleep(wait)
                else:
                    raise  # Non-retryable client error (400, 403, etc.)

        # All retries exhausted on primary model — try fallback
        if self.fallback_model and model != self.fallback_model:
            logger.warning(
                "Primary model %s exhausted retries. Trying fallback: %s",
                model,
                self.fallback_model,
            )
            return await self._call_with_retry(
                model=self.fallback_model,
                contents=contents,
                config=config,
            )

        raise last_error  # type: ignore[misc]

    async def extract_structured(
        self,
        text: str,
        prompt: str,
        response_schema: dict[str, Any],
    ) -> dict:
        """Send text + prompt and get structured JSON response."""
        estimated_tokens = self._estimate_tokens(text, prompt)
        logger.info(
            "Gemini structured call: ~%dK tokens estimated",
            estimated_tokens // 1000,
        )
        await self.rate_limiter.acquire(estimated_tokens)

        response = await self._call_with_retry(
            model=self.model,
            contents=[text, prompt],
            config={
                "response_mime_type": "application/json",
                "response_json_schema": response_schema,
                "temperature": 0.1,
            },
        )

        actual_tokens = response.usage_metadata.total_token_count
        self.rate_limiter.record_usage(actual_tokens)
        logger.info("Gemini response: %d actual tokens", actual_tokens)

        return json.loads(response.text)

    async def generate_text(self, text: str, prompt: str) -> str:
        """Send text + prompt and get free-form text response."""
        estimated_tokens = self._estimate_tokens(text, prompt)
        logger.info(
            "Gemini text call: ~%dK tokens estimated",
            estimated_tokens // 1000,
        )
        await self.rate_limiter.acquire(estimated_tokens)

        response = await self._call_with_retry(
            model=self.model,
            contents=[text, prompt],
            config={"temperature": 0.1},
        )

        actual_tokens = response.usage_metadata.total_token_count
        self.rate_limiter.record_usage(actual_tokens)
        logger.info("Gemini response: %d actual tokens", actual_tokens)

        return response.text
