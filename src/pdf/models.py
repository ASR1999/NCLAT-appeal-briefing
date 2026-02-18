from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class Page:
    """A single page extracted from a PDF."""

    number: int  # 1-based page number
    text: str  # Extracted text content
    tables: list[list] = field(default_factory=list)  # Tables detected on this page

    def to_dict(self) -> dict:
        return {"number": self.number, "text": self.text, "tables": self.tables}

    @classmethod
    def from_dict(cls, d: dict) -> Page:
        return cls(number=d["number"], text=d["text"], tables=d.get("tables", []))


@dataclass
class PagedDocument:
    """A PDF document parsed into pages with metadata."""

    pages: list[Page]
    source_path: str
    total_pages: int

    def save_to_cache(self, cache_path: Path) -> None:
        """Serialize to a JSON file for reuse."""
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "source_path": self.source_path,
            "total_pages": self.total_pages,
            "pages": [p.to_dict() for p in self.pages],
        }
        cache_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        logger.info("Cached parsed document to %s", cache_path)

    @classmethod
    def load_from_cache(cls, cache_path: Path) -> PagedDocument:
        """Deserialize from a cached JSON file."""
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        pages = [Page.from_dict(p) for p in data["pages"]]
        doc = cls(
            pages=pages,
            source_path=data["source_path"],
            total_pages=data["total_pages"],
        )
        logger.info(
            "Loaded cached document: %d pages, %d chars",
            doc.total_pages,
            sum(len(p.text) for p in doc.pages),
        )
        return doc

    def get_annotated_text(self, marker_format: str = "[PAGE {n}]") -> str:
        """Return full document text with page markers for LLM consumption.

        Example output:
            [PAGE 1]
            Text from page 1...

            [PAGE 2]
            Text from page 2...
        """
        sections = []
        for page in self.pages:
            marker = marker_format.format(n=page.number)
            # Include table text if tables were found on this page
            page_text = page.text
            if page.tables:
                table_text = self._format_tables(page.tables)
                if table_text:
                    page_text += f"\n\n[TABLES ON PAGE {page.number}]\n{table_text}"
            sections.append(f"{marker}\n{page_text}")
        return "\n\n".join(sections)

    def get_page_text(self, page_num: int) -> str:
        """Get text for a specific page number (1-based)."""
        for page in self.pages:
            if page.number == page_num:
                return page.text
        return ""

    def get_page_range_text(self, start: int, end: int) -> str:
        """Get text for a range of pages (inclusive, 1-based)."""
        texts = []
        for page in self.pages:
            if start <= page.number <= end:
                texts.append(f"[PAGE {page.number}]\n{page.text}")
        return "\n\n".join(texts)

    @staticmethod
    def _format_tables(tables: list[list]) -> str:
        """Format extracted tables as readable text."""
        parts = []
        for table_idx, table in enumerate(tables):
            if not table:
                continue
            rows = []
            for row in table:
                # Filter out None values and join cells
                cells = [str(c).strip() if c else "" for c in row]
                rows.append(" | ".join(cells))
            parts.append("\n".join(rows))
        return "\n---\n".join(parts)
