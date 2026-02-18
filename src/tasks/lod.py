from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

from config.prompts import LOD_SECTION_EXTRACTION_PROMPT, LOD_FULL_SCAN_PROMPT
from src.llm.gemini import GeminiClient
from src.llm.groq_client import GroqClient
from src.models import LoDEntry, LoDExtractionResult
from src.pdf.models import PagedDocument
from src.tasks.verifier import LoDVerifier

logger = logging.getLogger(__name__)


class LoDExtractor:
    """Task 1 pipeline: Extract List of Dates from an appeal."""

    def __init__(
        self,
        gemini: GeminiClient,
        groq: GroqClient,
        verification_batch_size: int = 3,
        output_dir: Optional[str] = None,
    ):
        self.gemini = gemini
        self.groq = groq
        self.verifier = LoDVerifier(groq, batch_size=verification_batch_size)
        self.output_dir = Path(output_dir) if output_dir else None

    async def extract(self, doc: PagedDocument) -> list[LoDEntry]:
        """Run the full LoD extraction pipeline.

        Stage 1: Extract from LoD section (Gemini)
        Stage 2: Scan full document for additional dates (Gemini)
        Stage 3: Verify all entries (Groq)
        Stage 4: Post-process (sort, deduplicate, renumber)
        """
        logger.info("=== TASK 1: LoD Extraction ===")

        # Stage 1: Extract from LoD section
        logger.info("Stage 1: Extracting from LoD section...")
        lod_entries = await self._extract_lod_section(doc)
        logger.info("Stage 1 complete: %d entries from LoD section", len(lod_entries))
        self._save_intermediate(lod_entries, "stage1_lod_section.json")

        # Stage 2: Scan for additional dates
        logger.info("Stage 2: Scanning full document for additional dates...")
        additional = await self._extract_additional_dates(doc, lod_entries)
        logger.info("Stage 2 complete: %d additional entries found", len(additional))
        all_entries = lod_entries + additional
        self._save_intermediate(all_entries, "stage2_all_entries.json")

        # Stage 3: Verify
        logger.info("Stage 3: Verifying %d entries with Groq...", len(all_entries))
        verified = await self.verifier.verify_entries(all_entries, doc)
        logger.info("Stage 3 complete: verification done")
        self._save_intermediate(verified, "stage3_verified.json")

        # Stage 4: Post-process
        logger.info("Stage 4: Post-processing...")
        final = self._post_process(verified)
        logger.info("Stage 4 complete: %d final entries", len(final))
        self._save_intermediate(final, "stage4_final.json")

        return final

    async def _extract_lod_section(self, doc: PagedDocument) -> list[LoDEntry]:
        """Stage 1: Extract entries from the explicit LoD section using Gemini."""
        annotated_text = doc.get_annotated_text()

        result = await self.gemini.extract_structured(
            text=annotated_text,
            prompt=LOD_SECTION_EXTRACTION_PROMPT,
            response_schema=LoDExtractionResult.model_json_schema(),
        )

        extraction = LoDExtractionResult(**result)
        return extraction.entries

    async def _extract_additional_dates(
        self,
        doc: PagedDocument,
        existing_entries: list[LoDEntry],
    ) -> list[LoDEntry]:
        """Stage 2: Scan the full document for additional dates not in the LoD section."""
        annotated_text = doc.get_annotated_text()

        # Prepare list of existing dates for dedup
        existing_dates = json.dumps(
            [
                {"date": e.date, "particular_summary": e.particular[:100]}
                for e in existing_entries
            ],
            ensure_ascii=False,
        )
        next_serial = max((e.serial_number for e in existing_entries), default=0) + 1

        prompt = LOD_FULL_SCAN_PROMPT.format(
            existing_dates=existing_dates,
            next_serial=next_serial,
        )

        result = await self.gemini.extract_structured(
            text=annotated_text,
            prompt=prompt,
            response_schema=LoDExtractionResult.model_json_schema(),
        )

        extraction = LoDExtractionResult(**result)
        return extraction.entries

    def _post_process(self, entries: list[LoDEntry]) -> list[LoDEntry]:
        """Sort chronologically, deduplicate, and renumber."""
        # Deduplicate: same date + very similar description
        deduped = self._deduplicate(entries)

        # Sort by date
        sorted_entries = sorted(deduped, key=self._date_sort_key)

        # Renumber
        for i, entry in enumerate(sorted_entries, start=1):
            entry.serial_number = i

        return sorted_entries

    @staticmethod
    def _date_sort_key(entry: LoDEntry) -> tuple:
        """Parse date for sorting. Returns (year, month, day) tuple.
        Handles DD.MM.YYYY, YYYY, and None.
        """
        if not entry.date:
            return (9999, 99, 99)  # Undated entries go to end

        date_str = entry.date.strip()

        # Try DD.MM.YYYY
        match = re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", date_str)
        if match:
            day, month, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
            return (year, month, day)

        # Try YYYY
        match = re.match(r"(\d{4})", date_str)
        if match:
            return (int(match.group(1)), 0, 0)

        return (9999, 99, 99)

    @staticmethod
    def _deduplicate(entries: list[LoDEntry]) -> list[LoDEntry]:
        """Remove duplicate entries (same date + similar description)."""
        seen: list[LoDEntry] = []

        for entry in entries:
            is_dup = False
            for existing in seen:
                if entry.date == existing.date:
                    # Check similarity: if first 80 chars of particular match
                    e_text = entry.particular[:80].lower().strip()
                    s_text = existing.particular[:80].lower().strip()
                    if e_text == s_text:
                        is_dup = True
                        # Keep the one with higher confidence
                        if entry.confidence > existing.confidence:
                            seen.remove(existing)
                            seen.append(entry)
                        break
            if not is_dup:
                seen.append(entry)

        return seen

    def _save_intermediate(self, entries: list[LoDEntry], filename: str) -> None:
        """Save intermediate results to disk for debugging/recovery."""
        if not self.output_dir:
            return
        self.output_dir.mkdir(parents=True, exist_ok=True)
        path = self.output_dir / filename
        data = [e.model_dump() for e in entries]
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
        logger.debug("Saved intermediate results to %s", path)
