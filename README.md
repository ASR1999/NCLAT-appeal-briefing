# NCLAT Legal Assistant

AI-powered tool that processes NCLAT/NCLT appeal PDFs to automatically extract:

1. **List of Dates (LoD)** — Chronological table of every significant dated event from the appeal, with summarized descriptions and source page numbers. Output: **Google Sheet**.
2. **Grounds Raised Briefing** — Structured analysis of the "Grounds Raised" section, classified under thematic headings with quoted judgments preserved verbatim. Output: **Google Doc**.

Built for advocates handling insolvency cases under the Insolvency and Bankruptcy Code, 2016.

---

## How It Works

```
Appeal PDF
    |
    v
PDF Parser (pymupdf4llm + pdfplumber)
    |  Extracts text page-by-page with [PAGE N] markers
    |  Detects tables (for LoD tables in the appeal)
    v
+---------------------------+     +---------------------------+
|  TASK 1: List of Dates    |     |  TASK 2: Grounds Raised   |
|                           |     |                           |
|  Stage 1: Extract LoD     |     |  Stage 1: Extract section |
|    section (Gemini)       |     |    verbatim (Gemini)      |
|                           |     |                           |
|  Stage 2: Scan full doc   |     |  Stage 2: Classify &      |
|    for extra dates        |     |    structure (Gemini)     |
|    (Gemini)               |     |                           |
|                           |     +---------------------------+
|  Stage 3: Cross-verify    |                 |
|    each entry (Groq)      |                 v
|                           |           Google Doc
|  Stage 4: Sort, dedup,    |      (headings, numbered points,
|    renumber               |       blockquoted judgments)
+---------------------------+
            |
            v
      Google Sheet
  (Sr.No, Date, Particular, Pg.No)
```

**Key design choices:**
- Gemini 2.5 Flash (1M token context) processes the entire 600-page document in a single call — no chunking, no lost cross-references
- Groq Llama 3.3 70B verifies extractions independently (different model family catches Gemini-specific errors)
- Both APIs are free tier with built-in rate limiting

---

## Prerequisites

- Python 3.10+
- A **Google AI Studio** API key (free) — [Get one here](https://aistudio.google.com/apikey)
- A **Groq** API key (free) — [Get one here](https://console.groq.com/keys)
- A **Google Cloud service account** with:
  - Google Sheets API enabled
  - Google Docs API enabled
  - Google Drive API enabled
  - A downloaded JSON key file

---

## Setup

### 1. Clone and install dependencies

```bash
cd nclat-legal-assistant
pip install -r requirements.txt
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env`:

```env
# Required — your LLM API keys
GEMINI_API_KEY=AIzaSy...your_key_here
GROQ_API_KEY=gsk_...your_key_here

# Required — path to Google service account JSON
GOOGLE_SERVICE_ACCOUNT_PATH=credentials/service_account.json

# Optional — advocate's Gmail to auto-share output documents
# If left empty, documents are created but not shared (you'd need
# to share them manually from the service account's Google Drive)
ADVOCATE_EMAIL=advocate@gmail.com
```

### 3. Place your Google service account key

```bash
cp /path/to/your/service_account.json credentials/service_account.json
```

> **Why `ADVOCATE_EMAIL`?** When a service account creates a Google Sheet or Doc, it's owned by the service account — invisible to humans. This email is used to `share` the created document with your advocate so she can actually open it. It's her **Gmail address**, not a sheet ID.

---

## Usage

### Run both tasks (default)

```bash
python main.py /path/to/appeal.pdf --sheet-name "Case XYZ LoD"
```

### Run only List of Dates

```bash
python main.py appeal.pdf --task lod --sheet-name "My LoD Sheet"
```

### Run only Grounds extraction

```bash
python main.py appeal.pdf --task grounds --doc-title "Grounds Briefing"
```

### Save locally only (skip Google upload)

```bash
python main.py appeal.pdf --task both --skip-google
```

Output saved to `./output/lod.csv`, `./output/lod.json`, and `./output/grounds.txt`.

### Skip verification (faster, less reliable)

```bash
python main.py appeal.pdf --task lod --skip-verification
```

Skips the Groq cross-check step. Useful for quick drafts or when Groq rate limits are exhausted.

### Verbose logging

```bash
python main.py appeal.pdf -v
```

### All options

```
usage: main.py [-h] [--task {lod,grounds,both}] [--sheet-name SHEET_NAME]
               [--doc-title DOC_TITLE] [--output-dir OUTPUT_DIR]
               [--skip-verification] [--skip-google] [-v]
               pdf_path

positional arguments:
  pdf_path              Path to the appeal PDF file

options:
  --task                lod | grounds | both (default: both)
  --sheet-name          Name for the Google Sheet (default: "NCLAT LoD")
  --doc-title           Title for the Google Doc (default: "<sheet-name> - Grounds")
  --output-dir          Local output directory (default: ./output)
  --skip-verification   Skip Groq verification step
  --skip-google         Save locally only, don't upload to Google
  -v, --verbose         Debug logging
```

---

## Changing Models

All model configuration is in `.env`. No code changes needed.

### Gemini (primary extraction)

```env
# Default — best balance of speed, quality, and free tier limits
GEMINI_MODEL=gemini-2.5-flash

# Higher quality, slower, stricter rate limits (5 RPM on free tier)
# GEMINI_MODEL=gemini-2.5-pro

# If you switch to Pro, update rate limits:
# GEMINI_RPM=5
# GEMINI_RPD=100
```

### Groq (verification)

```env
# Default — best quality on Groq free tier
GROQ_MODEL=llama-3.3-70b-versatile

# Faster, lower quality, much higher rate limits (14,400 RPD)
# GROQ_MODEL=llama-3.1-8b-instant
# GROQ_TPM=6000

# Newer Llama 4 models (higher TPM = faster verification)
# GROQ_MODEL=meta-llama/llama-4-scout-17b
# GROQ_TPM=30000
```

### Rate limit reference (free tier, Feb 2026)

| Model | RPM | TPM | RPD |
|-------|-----|-----|-----|
| `gemini-2.5-flash` | 10 | 250,000 | 250 |
| `gemini-2.5-pro` | 5 | 250,000 | 100 |
| `llama-3.3-70b-versatile` | 30 | 12,000 | 1,000 |
| `llama-3.1-8b-instant` | 30 | 6,000 | 14,400 |
| `meta-llama/llama-4-scout-17b` | 30 | 30,000 | 1,000 |

---

## Output Formats

### Task 1: List of Dates

**Google Sheet** with columns:

| Sr. No. | Date | Particular | Pg. No. |
|---------|------|-----------|---------|
| 1 | 29.10.2022 | CP (IB) No. 1241 of 2022 filed by the Corporate Debtor to Ld. NCLT for initiating CIRP. | |
| 2 | 19.11.2024 | Ld. NCLT, Mumbai admitted the Corporate Debtor into CIRP. | 476 |
| 3 | 24.01.2025 | Appellants submitted their EoI as MSME promoters of the Corporate Debtor.\n\nNote: Their MSME status was not disclosed in the IM or through CIRP. | M |

Also saved locally as `output/lod.csv` and `output/lod.json`.

### Task 2: Grounds Raised

**Google Doc** with:
- HEADING_1 title ("Submissions On Behalf Of The Appellants")
- HEADING_2 for each thematic group (Roman numerals)
- Numbered points in flowing legal prose
- Blockquoted judgment text (indented, italic)
- Bold judgment citations

Also saved locally as `output/grounds.txt`.

---

## Project Structure

```
nclat-legal-assistant/
├── main.py                       # CLI entry point
├── .env                          # API keys & config (git-ignored)
├── .env.example                  # Template for .env
├── requirements.txt              # Python dependencies
│
├── config/
│   ├── settings.py               # Pydantic settings (loaded from .env)
│   └── prompts/
│       ├── lod_extraction.py     # LoD section + full-scan prompts
│       ├── lod_verification.py   # Groq verification prompt
│       ├── grounds_extraction.py # Grounds section extraction prompt
│       └── grounds_formatting.py # Grounds classification prompt
│
├── src/
│   ├── models.py                 # Pydantic data models
│   ├── pdf/
│   │   ├── parser.py             # PDF → PagedDocument (pymupdf4llm + pdfplumber)
│   │   └── models.py             # Page, PagedDocument dataclasses
│   ├── llm/
│   │   ├── gemini.py             # Gemini client (structured JSON output)
│   │   ├── groq_client.py        # Groq client (verification)
│   │   └── rate_limiter.py       # Async token-aware rate limiter
│   ├── tasks/
│   │   ├── lod.py                # Task 1: 4-stage LoD pipeline
│   │   ├── grounds.py            # Task 2: 2-stage Grounds pipeline
│   │   └── verifier.py           # Cross-model batch verification
│   └── output/
│       ├── sheets.py             # Google Sheets writer (formatted)
│       ├── docs.py               # Google Docs writer (headings, quotes)
│       └── formatter.py          # Local file output (CSV, JSON, TXT)
│
├── credentials/
│   └── .gitkeep                  # Place service_account.json here
│
└── output/                       # Local output files (git-ignored)
```

---

## Estimated Processing Time

For a 600-page appeal (~155K tokens) on free tier APIs:

| Stage | API | Time |
|-------|-----|------|
| PDF parsing | Local | ~5s |
| LoD section extraction | Gemini | ~30s |
| Full document scan | Gemini | ~30s + rate limit wait |
| LoD verification (60 entries) | Groq | ~5-7 min |
| Grounds extraction | Gemini | ~30s |
| Grounds structuring | Gemini | ~20s |
| Google Sheets/Docs upload | Google API | ~5s |
| **Total** | | **~8-10 min** |

Verification runs in parallel with Grounds extraction (different APIs).

---

## Troubleshooting

### "Error loading settings"
Make sure `.env` exists in the project root with at least `GEMINI_API_KEY` and `GROQ_API_KEY` set.

### "SpreadsheetNotFound" or "HttpError 403"
Your service account needs the Google Sheets API, Google Docs API, and Google Drive API enabled in Google Cloud Console.

### Google Sheet/Doc created but advocate can't see it
Set `ADVOCATE_EMAIL` in `.env` to her Gmail. The service account owns the document — without sharing, only the service account can access it.

### Rate limit errors
The tool has built-in retry logic (exponential backoff, 3 attempts). If you still hit limits:
- Wait a few minutes and retry
- Switch to a model with higher limits (e.g., `llama-3.1-8b-instant` for Groq)
- Use `--skip-verification` to avoid Groq entirely

### Intermediate results
If the pipeline fails mid-way, intermediate results are saved in `output/lod_intermediate/` and `output/grounds_intermediate/`. You can inspect these JSON files to see what was extracted before the failure.
