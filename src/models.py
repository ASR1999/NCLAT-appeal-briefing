from __future__ import annotations

from pydantic import BaseModel, Field
from typing import Optional


class LoDEntry(BaseModel):
    """A single entry in the List of Dates."""

    serial_number: int = Field(description="Sequential number")
    date: Optional[str] = Field(
        default=None,
        description="Date in DD.MM.YYYY or YYYY format, or null if no date",
    )
    particular: str = Field(description="Summarized description of the event")
    note: Optional[str] = Field(
        default=None,
        description="Additional note (e.g., 'Note: ...' observations)",
    )
    page_numbers: Optional[str] = Field(
        default=None,
        description="Source page(s) from the PDF, e.g. '510@ 512'",
    )
    confidence: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Model confidence in extraction accuracy",
    )
    source_section: str = Field(
        default="lod_section",
        description="Section of the appeal this was extracted from",
    )


class LoDExtractionResult(BaseModel):
    """Full result from a Gemini extraction pass."""

    entries: list[LoDEntry]


class VerificationEntry(BaseModel):
    """Verification result for a single LoD entry."""

    entry_serial: int
    date_correct: bool
    description_accurate: bool
    page_number_correct: bool
    suggested_corrections: Optional[dict] = Field(
        default=None,
        description="Dict of {field: corrected_value} if corrections needed",
    )
    verified: bool = Field(description="True only if all checks pass")


class VerificationResult(BaseModel):
    """Batch verification result from Groq."""

    verifications: list[VerificationEntry]


class GroundPoint(BaseModel):
    """A single point within a ground."""

    text: str = Field(description="The point text in flowing legal prose")
    quoted_judgment: Optional[str] = Field(
        default=None,
        description="Verbatim text of any quoted judgment",
    )
    judgment_citation: Optional[str] = Field(
        default=None,
        description="Citation e.g. '2026 SCC OnLine SC 82'",
    )
    page_reference: Optional[str] = Field(
        default=None,
        description="Page reference from the appeal",
    )
    sub_points: Optional[list[str]] = Field(
        default=None,
        description="Sub-points (a, b, c...) if any",
    )


class Ground(BaseModel):
    """A classified ground raised in the appeal."""

    heading: str = Field(
        description="Thematic heading, e.g. 'Violation of principles of natural justice'"
    )
    roman_numeral: str = Field(description="Roman numeral label, e.g. 'I', 'II'")
    points: list[GroundPoint] = Field(description="Individual arguments under this ground")


class GroundsResult(BaseModel):
    """Full result from Grounds extraction and structuring."""

    title: str = Field(
        default="Submissions On Behalf Of The Appellants",
        description="Title of the briefing note",
    )
    grounds: list[Ground]
