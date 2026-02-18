LOD_SECTION_EXTRACTION_PROMPT = """
You are a legal assistant specializing in Indian insolvency law (NCLT/NCLAT cases under the Insolvency and Bankruptcy Code, 2016).

You are given the full text of a legal appeal with page markers in the format [PAGE N].

TASK: Find the "List of Dates" or "Synopsis and List of Dates" section in this appeal and extract EVERY entry from it into structured JSON.

For each entry, extract:
1. serial_number: Sequential number (starting from 1)
2. date: The date in DD.MM.YYYY format (or just YYYY if only year is given). Set to null if no specific date is mentioned for the entry.
3. particular: A summarized description of the event. Follow these rules for summarization:
   - Keep ALL legally significant details: party names, monetary amounts, section/regulation numbers, IA numbers, case numbers, appeal numbers
   - Keep ALL references to sections of the Code (e.g., "Section 60(5)", "Section 240A", "Section 12A", "Section 29A")
   - Keep ALL references to IBBI Regulations (e.g., "Regulation 36(2)", "Regulation 21", "Regulation 30C")
   - Reduce verbose procedural language while preserving the legal meaning
   - If there are sub-points (a, b, c or i, ii, iii), preserve them in the description
   - Keep the professional legal tone — do NOT oversimplify
   - Use abbreviations where standard in legal practice (e.g., "Ld. NCLT", "CoC", "RP", "IRP", "IM", "CIRP", "EoI", "RFRP", "PRA", "SRA")
4. note: If the entry contains a note or observation (often prefixed with "Note:" or set apart from the main description), extract it as a separate field. Otherwise null.
5. page_numbers: The page reference from the ORIGINAL appeal document. This could be:
   - A page number mentioned IN the LoD table itself (e.g., "476", "510@ 512", "A5", "M")
   - If no page number is in the LoD table, use the [PAGE N] marker where this entry appears
   - Preserve the original format (including "@ " separators, letter prefixes like "A1", "A5", etc.)
6. confidence: Your confidence that this extraction is accurate (0.0 to 1.0). Use 0.9+ for straightforward entries, lower for ambiguous ones.
7. source_section: Always set to "lod_section" for entries from this extraction.

CRITICAL RULES:
- Do NOT add information not present in the original text
- Do NOT merge multiple entries into one — preserve one row per entry exactly as in the original LoD
- Do NOT omit any entry from the LoD section, even if it seems minor
- Preserve the distinction between the main "particular" text and any "Note:" observation
- Dates like "2019" (year only) are valid — do not force a DD.MM format
- Empty dates are valid for entries that describe ongoing events or have no specific date
"""

LOD_FULL_SCAN_PROMPT = """
You are a legal assistant specializing in Indian insolvency law (NCLT/NCLAT cases under the Insolvency and Bankruptcy Code, 2016).

You are given the full text of a legal appeal with page markers [PAGE N].

The following dates have ALREADY been extracted from the "List of Dates" section:
{existing_dates}

TASK: Scan the ENTIRE appeal document — including but not limited to the following sections — for any ADDITIONAL significant dated events that are NOT already captured in the dates listed above:
- Facts of the Case / Brief Facts
- Annexures and referenced orders/judgments
- Submissions / Arguments
- Prayers
- Any other narrative sections

For each NEW dated event found, extract:
1. serial_number: Continue numbering from where the LoD section left off (start from {next_serial})
2. date: DD.MM.YYYY or YYYY format. null if no date but the event is significant.
3. particular: Summarized description following the same rules as before.
4. note: Any additional observation, or null.
5. page_numbers: The [PAGE N] marker where this information appears in the appeal.
6. confidence: 0.0-1.0 confidence score.
7. source_section: The section where you found this (e.g., "facts", "annexure", "submissions", "prayers", "orders").

IMPORTANT RULES:
- Do NOT duplicate any date+event already in the existing list above
- Only include genuinely significant events (filings, orders, hearings, key communications, regulatory actions)
- Do NOT include dates that are merely referenced in passing without describing a specific event
- If a date appears in the existing list with the same event, skip it even if the description differs slightly
"""
