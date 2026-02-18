from __future__ import annotations

import json
import logging

from groq import Groq
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from .rate_limiter import TokenAwareRateLimiter

logger = logging.getLogger(__name__)


class GroqClient:
    """Wrapper around Groq API with rate limiting and retry logic."""

    def __init__(
        self,
        api_key: str,
        model: str = "llama-3.3-70b-versatile",
        rpm: int = 30,
        tpm: int = 12_000,
        rpd: int = 1_000,
    ):
        self.client = Groq(api_key=api_key)
        self.model = model
        self.rate_limiter = TokenAwareRateLimiter(rpm=rpm, tpm=tpm, rpd=rpd)

    def _estimate_tokens(self, *texts: str) -> int:
        """Rough token estimate: ~4 chars per token + buffer."""
        total_chars = sum(len(t) for t in texts)
        return (total_chars // 4) + 500

    @retry(
        wait=wait_exponential(multiplier=2, min=4, max=60),
        stop=stop_after_attempt(3),
        retry=retry_if_exception_type((Exception,)),
        before_sleep=lambda retry_state: logger.warning(
            "Groq call failed, retrying in %s seconds...",
            retry_state.next_action.sleep,
        ),
    )
    async def verify(
        self,
        source_text: str,
        claim: str,
        system_prompt: str,
    ) -> dict:
        """Verify a claim against source text.

        Args:
            source_text: The original text from specific pages.
            claim: JSON-serialized entries to verify.
            system_prompt: The verification instruction prompt.

        Returns:
            Parsed JSON dict with verification results.
        """
        user_message = (
            f"SOURCE TEXT:\n{source_text}\n\n"
            f"CLAIMS TO VERIFY:\n{claim}"
        )

        estimated_tokens = self._estimate_tokens(system_prompt, user_message)
        logger.debug(
            "Groq verify call: ~%d tokens estimated", estimated_tokens
        )
        await self.rate_limiter.acquire(estimated_tokens)

        # Groq client is synchronous — run in thread for async compat
        import asyncio

        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message},
                ],
                response_format={"type": "json_object"},
                temperature=0.0,
            ),
        )

        actual_tokens = response.usage.total_tokens
        self.rate_limiter.record_usage(actual_tokens)
        logger.debug("Groq response: %d actual tokens", actual_tokens)

        return json.loads(response.choices[0].message.content)
