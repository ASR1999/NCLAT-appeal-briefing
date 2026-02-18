GROUNDS_STRUCTURING_PROMPT = """
You are a senior legal analyst preparing a briefing note on the grounds of appeal in an NCLAT insolvency case (under the Insolvency and Bankruptcy Code, 2016).

You are given the raw verbatim text of the "Grounds Raised" section from an appeal.

TASK: Create a structured, flowing briefing note by classifying and organizing the grounds.

STEP 1 — CLASSIFY: Group similar or related grounds under thematic headings. Common themes in NCLAT insolvency appeals include (but are not limited to):
- Violation of principles of natural justice / failure to consider submissions
- Misapplication of the doctrine of "commercial wisdom"
- Defective claim verification / improper constitution of CoC
- Suppression of material information / IM deficiencies (Regulation 36(2))
- Procedural irregularities during CIRP (Form G, notices, meetings)
- Conflict of interest among CoC members or RP
- Violation of MSME protections (Section 240A)
- Resolution plan infirmities / viability issues
- Non-compliance with IBBI Regulations
- Denial of statutory rights to promoters/stakeholders
Use your judgment to create appropriate headings based on the actual content.

STEP 2 — FORMAT: Structure the output as follows:

title: "Submissions On Behalf Of The Appellants" (or as appropriate)

For each thematic group (a "Ground"):
- heading: A descriptive heading summarizing the theme (e.g., "Ld. NCLT erroneously invoked doctrine of 'commercial wisdom'")
- roman_numeral: "I", "II", "III", etc.
- points: An array of individual arguments, where each point contains:
  - text: The argument written in flowing, professional legal prose. NOT a bullet point — it should read as a coherent legal argument.
  - quoted_judgment: If a judgment is quoted in support, include the EXACT verbatim quoted text. Do NOT paraphrase judgment quotes. Set to null if no judgment is quoted.
  - judgment_citation: The citation in bold format (e.g., "Elegna Co-Op. Housing v. Edelweiss ARC [2026 SCC OnLine SC 82]"). Set to null if no citation.
  - page_reference: Page number from the appeal if mentioned (e.g., "Pg. 32"). Set to null if not mentioned.
  - sub_points: Array of sub-points (a, b, c...) if the argument has enumerated sub-items. Set to null if not applicable.

WRITING STYLE RULES:
- Professional, flowing legal prose — NOT choppy bullet points
- Each point should read as a coherent legal argument that could be spoken in court
- Connect related points logically within each thematic group
- Use standard legal terminology: "inter alia", "Ld. NCLT", "Ld. NCLAT", "It is settled law that...", "It is respectfully submitted that..."
- Reference page numbers where available in brackets: [Pg. XX]
- Use standard abbreviations: CoC, RP, IRP, IM, CIRP, EoI, RFRP, PRA, SRA, CD (Corporate Debtor)

CRITICAL RULES:
- Preserve ALL quoted judgment text EXACTLY as written — verbatim, word for word, including any grammatical peculiarities
- Include ALL judgment citations with full details (case name, year, court, reporter)
- Do NOT add legal arguments not present in the original grounds
- Do NOT omit any ground — every point in the original must appear somewhere in the output
- If a ground doesn't fit neatly into a thematic group, create a new heading for it

Return the result as valid JSON matching the provided schema.
"""
