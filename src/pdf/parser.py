from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path

import pdfplumber
import pymupdf4llm

from .models import Page, PagedDocument

logger = logging.getLogger(__name__)

DEFAULT_CACHE_DIR = Path(".cache/parsed_pdfs")


class PDFParser:
    """Extracts text and tables from PDF files while preserving page numbers.

    Caches results on disk so the same PDF is only parsed once.
    Cache key: filename + file size (fast check, no full-file hashing).
    """

    def __init__(self, cache_dir: str | Path | None = DEFAULT_CACHE_DIR):
        self.cache_dir = Path(cache_dir) if cache_dir else None

    def parse(self, pdf_path: str) -> PagedDocument:
        """Parse a PDF file into a PagedDocument.

        Returns a cached result if the same file (name + size) was parsed before.
        """
        pdf_path_obj = Path(pdf_path)

        # Try loading from cache
        if self.cache_dir:
            cache_path = self._cache_path_for(pdf_path_obj)
            if cache_path.exists():
                logger.info("Cache hit for %s", pdf_path_obj.name)
                return PagedDocument.load_from_cache(cache_path)
            logger.info("Cache miss for %s — parsing from scratch", pdf_path_obj.name)

        # Full parse
        doc = self._parse_fresh(pdf_path)

        # Save to cache
        if self.cache_dir:
            doc.save_to_cache(cache_path)

        return doc

    def _parse_fresh(self, pdf_path: str) -> PagedDocument:
        """Parse a PDF without cache."""
        logger.info("Parsing PDF: %s", pdf_path)

        # Step 1: Extract text via pymupdf4llm (returns markdown per page)
        page_chunks = pymupdf4llm.to_markdown(pdf_path, page_chunks=True)
        logger.info("Extracted text from %d pages", len(page_chunks))

        # Step 2: Extract tables via pdfplumber
        tables_by_page = self._extract_tables(pdf_path)
        if tables_by_page:
            logger.info("Found tables on %d pages", len(tables_by_page))

        # Step 3: Build PagedDocument
        pages = []
        for chunk in page_chunks:
            page_num = chunk["metadata"]["page"] + 1  # 0-indexed → 1-indexed
            text = chunk["text"].strip()

            pages.append(
                Page(
                    number=page_num,
                    text=text,
                    tables=tables_by_page.get(page_num, []),
                )
            )

        doc = PagedDocument(
            pages=pages,
            source_path=pdf_path,
            total_pages=len(pages),
        )
        logger.info(
            "PagedDocument created: %d pages, %d chars total",
            doc.total_pages,
            sum(len(p.text) for p in doc.pages),
        )
        return doc

    def _cache_path_for(self, pdf_path: Path) -> Path:
        """Generate a cache file path from filename + file size.

        Key = sha256(filename + filesize) → deterministic, collision-resistant.
        """
        file_size = pdf_path.stat().st_size
        key_str = f"{pdf_path.name}:{file_size}"
        key_hash = hashlib.sha256(key_str.encode()).hexdigest()[:16]
        return self.cache_dir / f"{pdf_path.stem}_{key_hash}.json"

    def _extract_tables(self, pdf_path: str) -> dict[int, list]:
        """Extract tables from each page using pdfplumber."""
        tables_by_page: dict[int, list] = {}
        try:
            with pdfplumber.open(pdf_path) as pdf:
                for page in pdf.pages:
                    found = page.extract_tables()
                    if found:
                        valid_tables = [
                            t for t in found if t and len(t) > 1
                        ]
                        if valid_tables:
                            tables_by_page[page.page_number] = valid_tables
        except Exception as e:
            logger.warning("pdfplumber table extraction failed: %s", e)

        return tables_by_page
