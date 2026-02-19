#!/usr/bin/env python3
"""NCLAT Legal Assistant — Extracts List of Dates and Grounds from appeals."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from config.settings import Settings
from src.llm.gemini import GeminiClient
from src.llm.groq_client import GroqClient
from src.output.docs import DocsWriter
from src.output.formatter import save_lod_csv, save_lod_json, save_grounds_text
from src.output.sheets import SheetsWriter
from src.pdf.parser import PDFParser
from src.tasks.grounds import GroundsExtractor
from src.tasks.lod import LoDExtractor

logger = logging.getLogger(__name__)


def setup_logging(verbose: bool = False) -> None:
    """Configure logging."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    # Quiet noisy libraries
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("google").setLevel(logging.WARNING)


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="NCLAT Legal Assistant — Extract LoD and Grounds from appeal PDFs",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py appeal.pdf --task both --sheet-name "Case XYZ LoD"
  python main.py appeal.pdf --task lod --sheet-name "LoD Sheet"
  python main.py appeal.pdf --task grounds --doc-title "Grounds Brief"
        """,
    )
    parser.add_argument(
        "pdf_path",
        type=str,
        help="Path to the appeal PDF file",
    )
    parser.add_argument(
        "--task",
        choices=["lod", "grounds", "both"],
        default="both",
        help="Which task to run (default: both)",
    )
    parser.add_argument(
        "--sheet-name",
        type=str,
        default="NCLAT LoD",
        help="Name for the Google Sheet (Task 1)",
    )
    parser.add_argument(
        "--doc-title",
        type=str,
        default=None,
        help="Title for the Google Doc (Task 2). Defaults to '<sheet-name> - Grounds'",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="./output",
        help="Directory for local output files (CSV, JSON, intermediate results)",
    )
    parser.add_argument(
        "--skip-verification",
        action="store_true",
        help="Skip Groq verification step (faster but less reliable)",
    )
    parser.add_argument(
        "--skip-google",
        action="store_true",
        help="Skip Google Sheets/Docs upload (save locally only)",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose/debug logging",
    )
    return parser.parse_args()


async def run_task1(
    doc,
    gemini: GeminiClient,
    groq: GroqClient,
    settings: Settings,
    args: argparse.Namespace,
) -> None:
    """Run Task 1: LoD Extraction."""
    output_dir = Path(args.output_dir)

    lod_extractor = LoDExtractor(
        gemini=gemini,
        groq=groq,
        verification_batch_size=settings.verification_batch_size,
        output_dir=str(output_dir / "lod_intermediate"),
    )

    if args.skip_verification:
        # Monkey-patch to skip verification
        lod_extractor.verifier = None
        original_extract = lod_extractor.extract

        async def extract_no_verify(doc):
            logger.info("=== TASK 1: LoD Extraction (no verification) ===")
            logger.info("Stage 1: Extracting from LoD section...")
            lod_entries = await lod_extractor._extract_lod_section(doc)
            logger.info("Stage 1: %d entries", len(lod_entries))

            logger.info("Stage 2: Scanning for additional dates...")
            additional = await lod_extractor._extract_additional_dates(doc, lod_entries)
            logger.info("Stage 2: %d additional entries", len(additional))

            all_entries = lod_entries + additional
            final = lod_extractor._post_process(all_entries)
            logger.info("Final: %d entries", len(final))
            return final

        lod_entries = await extract_no_verify(doc)
    else:
        lod_entries = await lod_extractor.extract(doc)

    # Save locally
    save_lod_csv(lod_entries, output_dir / "lod.csv")
    save_lod_json(lod_entries, output_dir / "lod.json")

    # Upload to Google Sheets
    if not args.skip_google:
        try:
            sheets = SheetsWriter(
                credentials_path=settings.google_service_account_path,
                advocate_email=settings.advocate_email or None,
            )
            sheet_url = sheets.write_lod(lod_entries, args.sheet_name)
            print(f"\nLoD Google Sheet: {sheet_url}")
        except Exception as e:
            logger.error("Google Sheets upload failed: %s", e)
            print(f"\nGoogle Sheets upload failed: {e}")
            print("Make sure the Google Sheets API is enabled in your Cloud Console.")
            print(f"LoD saved locally to: {output_dir / 'lod.csv'}")
    else:
        print(f"\nLoD saved locally to: {output_dir / 'lod.csv'}")

    print(f"Total LoD entries: {len(lod_entries)}")


async def run_task2(
    doc,
    gemini: GeminiClient,
    settings: Settings,
    args: argparse.Namespace,
) -> None:
    """Run Task 2: Grounds Extraction."""
    output_dir = Path(args.output_dir)

    grounds_extractor = GroundsExtractor(
        gemini=gemini,
        output_dir=str(output_dir / "grounds_intermediate"),
    )

    grounds = await grounds_extractor.extract(doc)

    # Save locally
    save_grounds_text(grounds, output_dir / "grounds.txt")

    # Upload to Google Doc
    if not args.skip_google:
        try:
            doc_title = args.doc_title or f"{args.sheet_name} - Grounds"
            docs_writer = DocsWriter(
                credentials_path=settings.google_service_account_path,
                advocate_email=settings.advocate_email or None,
            )
            doc_url = docs_writer.write_grounds(grounds, doc_title)
            print(f"\nGrounds Google Doc: {doc_url}")
        except Exception as e:
            logger.error("Google Docs upload failed: %s", e)
            print(f"\nGoogle Docs upload failed: {e}")
            print("Make sure the Google Docs API is enabled in your Cloud Console.")
            print(f"Grounds saved locally to: {output_dir / 'grounds.txt'}")
    else:
        print(f"\nGrounds saved locally to: {output_dir / 'grounds.txt'}")

    print(f"Total ground categories: {len(grounds.grounds)}")
    for g in grounds.grounds:
        print(f"  {g.roman_numeral}. {g.heading} ({len(g.points)} points)")


async def main() -> None:
    """Main entry point."""
    args = parse_args()
    setup_logging(verbose=args.verbose)

    # Validate PDF path
    pdf_path = Path(args.pdf_path)
    if not pdf_path.exists():
        print(f"Error: PDF file not found: {pdf_path}")
        sys.exit(1)

    # Load settings
    try:
        settings = Settings()
    except Exception as e:
        print(f"Error loading settings: {e}")
        print("Make sure .env file exists with GEMINI_API_KEY and GROQ_API_KEY")
        sys.exit(1)

    # Step 1: Parse PDF
    print(f"Parsing PDF: {pdf_path}")
    pdf_parser = PDFParser()
    doc = pdf_parser.parse(str(pdf_path))
    print(f"Extracted {doc.total_pages} pages ({sum(len(p.text) for p in doc.pages):,} chars)")

    # Initialize LLM clients
    gemini = GeminiClient(
        api_key=settings.gemini_api_key,
        model=settings.gemini_model,
        fallback_model=settings.gemini_fallback_model,
        rpm=settings.gemini_rpm,
        tpm=settings.gemini_tpm,
        rpd=settings.gemini_rpd,
        max_retries=settings.gemini_max_retries,
    )
    groq = GroqClient(
        api_key=settings.groq_api_key,
        model=settings.groq_model,
        rpm=settings.groq_rpm,
        tpm=settings.groq_tpm,
        rpd=settings.groq_rpd,
    )

    # Run tasks
    if args.task in ("lod", "both"):
        await run_task1(doc, gemini, groq, settings, args)

    if args.task in ("grounds", "both"):
        await run_task2(doc, gemini, settings, args)

    print("\nDone!")


if __name__ == "__main__":
    asyncio.run(main())
