from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

from config.prompts import GROUNDS_EXTRACTION_PROMPT, GROUNDS_STRUCTURING_PROMPT
from src.llm.gemini import GeminiClient
from src.models import GroundsResult
from src.pdf.models import PagedDocument

logger = logging.getLogger(__name__)


class GroundsExtractor:
    """Task 2 pipeline: Extract and structure Grounds Raised from an appeal."""

    def __init__(
        self,
        gemini: GeminiClient,
        output_dir: Optional[str] = None,
    ):
        self.gemini = gemini
        self.output_dir = Path(output_dir) if output_dir else None

    async def extract(self, doc: PagedDocument) -> GroundsResult:
        """Run the full Grounds extraction pipeline.

        Stage 1: Locate and extract the Grounds section verbatim (Gemini)
        Stage 2: Classify, structure, and format into briefing note (Gemini)
        """
        logger.info("=== TASK 2: Grounds Extraction ===")

        # Stage 1: Extract raw grounds section
        logger.info("Stage 1: Extracting Grounds section verbatim...")
        raw_grounds = await self._extract_raw_grounds(doc)
        logger.info(
            "Stage 1 complete: extracted %d chars of grounds text",
            len(raw_grounds),
        )
        self._save_intermediate(raw_grounds, "grounds_raw.txt")

        # Stage 2: Structure and classify
        logger.info("Stage 2: Structuring and classifying grounds...")
        structured = await self._structure_grounds(raw_grounds)
        logger.info(
            "Stage 2 complete: %d thematic groups identified",
            len(structured.grounds),
        )
        self._save_intermediate(
            json.dumps(structured.model_dump(), indent=2, ensure_ascii=False),
            "grounds_structured.json",
        )

        return structured

    async def _extract_raw_grounds(self, doc: PagedDocument) -> str:
        """Stage 1: Locate and extract the Grounds section verbatim."""
        annotated_text = doc.get_annotated_text()

        raw_text = await self.gemini.generate_text(
            text=annotated_text,
            prompt=GROUNDS_EXTRACTION_PROMPT,
        )

        return raw_text

    async def _structure_grounds(self, raw_grounds: str) -> GroundsResult:
        """Stage 2: Classify and structure the raw grounds into a briefing note."""
        result = await self.gemini.extract_structured(
            text=raw_grounds,
            prompt=GROUNDS_STRUCTURING_PROMPT,
            response_schema=GroundsResult.model_json_schema(),
        )

        return GroundsResult(**result)

    def _save_intermediate(self, content: str, filename: str) -> None:
        """Save intermediate results to disk for debugging/recovery."""
        if not self.output_dir:
            return
        self.output_dir.mkdir(parents=True, exist_ok=True)
        path = self.output_dir / filename
        path.write_text(content, encoding="utf-8")
        logger.debug("Saved intermediate results to %s", path)
