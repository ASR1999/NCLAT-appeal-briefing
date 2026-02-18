from __future__ import annotations

import asyncio
import logging
import time
from collections import deque

logger = logging.getLogger(__name__)


class TokenAwareRateLimiter:
    """Rate limiter that tracks both requests per minute (RPM) and tokens per minute (TPM).

    Uses a sliding window approach for both RPM and TPM limits.
    Also enforces a daily request limit (RPD).
    """

    def __init__(self, rpm: int, tpm: int, rpd: int):
        self.rpm = rpm
        self.tpm = tpm
        self.rpd = rpd
        self._request_times: deque[float] = deque()
        self._token_usage: deque[tuple[float, int]] = deque()  # (timestamp, tokens)
        self._daily_count = 0
        self._daily_reset_time = time.time()

    def _prune_old_entries(self, now: float) -> None:
        """Remove entries older than 60 seconds from sliding windows."""
        cutoff = now - 60.0

        while self._request_times and self._request_times[0] < cutoff:
            self._request_times.popleft()

        while self._token_usage and self._token_usage[0][0] < cutoff:
            self._token_usage.popleft()

        # Reset daily counter if 24h have passed
        if now - self._daily_reset_time >= 86400:
            self._daily_count = 0
            self._daily_reset_time = now

    def _current_tpm(self) -> int:
        """Calculate current tokens used in the last 60 seconds."""
        return sum(tokens for _, tokens in self._token_usage)

    async def acquire(self, estimated_tokens: int) -> None:
        """Wait until we have capacity for a request with estimated_tokens.

        Blocks until both RPM and TPM limits allow the request.
        """
        wait_count = 0
        while True:
            now = time.time()
            self._prune_old_entries(now)

            rpm_ok = len(self._request_times) < self.rpm
            tpm_ok = self._current_tpm() + estimated_tokens <= self.tpm
            rpd_ok = self._daily_count < self.rpd

            if rpm_ok and tpm_ok and rpd_ok:
                self._request_times.append(now)
                self._daily_count += 1
                if wait_count > 0:
                    logger.info(
                        "Rate limiter released after %.1fs wait",
                        wait_count,
                    )
                return

            if not rpd_ok:
                logger.warning(
                    "Daily request limit reached (%d/%d). "
                    "Waiting for daily reset.",
                    self._daily_count,
                    self.rpd,
                )

            wait_count += 1
            await asyncio.sleep(1.0)

    def record_usage(self, actual_tokens: int) -> None:
        """Record actual token usage after a request completes."""
        self._token_usage.append((time.time(), actual_tokens))
        logger.debug(
            "Recorded %d tokens. Current TPM usage: %d/%d",
            actual_tokens,
            self._current_tpm(),
            self.tpm,
        )
