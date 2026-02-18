from __future__ import annotations

import json
import logging
import re

from tqdm import tqdm

from config.prompts import LOD_VERIFICATION_PROMPT
from src.llm.groq_client import GroqClient
from src.models import LoDEntry, VerificationResult
from src.pdf.models import PagedDocument

logger = logging.getLogger(__name__)


def parse_page_references(page_str: str) -> list[int]:
    """Parse page number strings into a list of integer page numbers.

    Handles formats like:
    - "476"          → [476]
    - "510@ 512"     → [510, 512]
    - "510@\\n512"   → [510, 512]
    - "A5\\n953"     → [953]  (skip non-numeric refs)
    - "A1\\n194@205" → [194, 205]
    - ""             → []
    """
    if not page_str:
        return []

    # Split on @, newlines, spaces, commas
    parts = re.split(r"[@\n,\s]+", page_str.strip())
    page_nums = []
    for part in parts:
        # Extract numeric portion
        match = re.search(r"(\d+)", part.strip())
        if match:
            page_nums.append(int(match.group(1)))
    return page_nums


class LoDVerifier:
    """Verifies extracted LoD entries against source text using Groq."""

    def __init__(self, groq: GroqClient, batch_size: int = 3):
        self.groq = groq
        self.batch_size = batch_size

    async def verify_entries(
        self,
        entries: list[LoDEntry],
        doc: PagedDocument,
    ) -> list[LoDEntry]:
        """Verify each LoD entry against source pages using Groq.

        Batches entries to respect Groq's 12K TPM limit.
        Returns entries with confidence adjusted based on verification.
        """
        if not entries:
            return entries

        batches = [
            entries[i : i + self.batch_size]
            for i in range(0, len(entries), self.batch_size)
        ]
        verified: list[LoDEntry] = []

        logger.info(
            "Verifying %d entries in %d batches (batch_size=%d)",
            len(entries),
            len(batches),
            self.batch_size,
        )

        for batch_idx, batch in enumerate(
            tqdm(batches, desc="Verifying LoD entries")
        ):
            try:
                batch_result = await self._verify_batch(batch, doc)
                verified.extend(batch_result)
            except Exception as e:
                logger.warning(
                    "Verification batch %d failed: %s. Keeping entries as-is.",
                    batch_idx,
                    e,
                )
                # Keep entries but lower confidence
                for entry in batch:
                    entry_copy = entry.model_copy()
                    entry_copy.confidence *= 0.7
                    verified.append(entry_copy)

        return verified

    async def _verify_batch(
        self,
        batch: list[LoDEntry],
        doc: PagedDocument,
    ) -> list[LoDEntry]:
        """Verify a batch of entries against their source pages."""
        # Collect source text for pages referenced by this batch
        source_context = self._collect_source_context(batch, doc)

        if not source_context.strip():
            logger.debug("No source context found for batch, skipping verification")
            return batch

        claims = json.dumps(
            [e.model_dump(exclude={"confidence"}) for e in batch],
            indent=2,
            ensure_ascii=False,
        )

        result = await self.groq.verify(
            source_text=source_context,
            claim=claims,
            system_prompt=LOD_VERIFICATION_PROMPT,
        )

        verification = VerificationResult(**result)
        return self._apply_verifications(batch, verification)

    def _collect_source_context(
        self,
        batch: list[LoDEntry],
        doc: PagedDocument,
    ) -> str:
        """Gather source page text for all entries in a batch."""
        seen_pages: set[int] = set()
        parts: list[str] = []

        for entry in batch:
            page_nums = parse_page_references(entry.page_numbers or "")
            for pn in page_nums:
                if pn not in seen_pages and 1 <= pn <= doc.total_pages:
                    seen_pages.add(pn)
                    text = doc.get_page_text(pn)
                    if text:
                        parts.append(f"[PAGE {pn}]\n{text}")

        return "\n\n".join(parts)

    @staticmethod
    def _apply_verifications(
        batch: list[LoDEntry],
        verification: VerificationResult,
    ) -> list[LoDEntry]:
        """Apply verification results to entries, adjusting confidence."""
        results: list[LoDEntry] = []

        # Build lookup by serial number
        ver_lookup = {v.entry_serial: v for v in verification.verifications}

        for entry in batch:
            ver = ver_lookup.get(entry.serial_number)
            if ver is None:
                # No verification result for this entry
                results.append(entry)
                continue

            entry_copy = entry.model_copy()

            if ver.verified:
                # All checks passed — boost confidence slightly
                entry_copy.confidence = min(1.0, entry_copy.confidence * 1.05)
            else:
                # Apply corrections if available
                if ver.suggested_corrections:
                    for field, value in ver.suggested_corrections.items():
                        if hasattr(entry_copy, field):
                            setattr(entry_copy, field, value)
                    entry_copy.confidence *= 0.8
                else:
                    entry_copy.confidence *= 0.6

            results.append(entry_copy)

        return results
