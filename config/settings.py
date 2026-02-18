from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application settings loaded from .env file."""

    # API Keys
    gemini_api_key: str = Field(..., description="Google AI Studio API key")
    groq_api_key: str = Field(..., description="Groq API key")

    # Google Service Account
    google_service_account_path: str = Field(
        default="credentials/service_account.json",
        description="Path to Google service account JSON",
    )

    # Advocate's email (for sharing Google Sheets/Docs)
    advocate_email: str = Field(
        default="",
        description="Email to share output documents with",
    )

    # Gemini settings
    gemini_model: str = Field(
        default="gemini-2.5-flash",
        description="Gemini model to use",
    )
    gemini_fallback_model: str = Field(
        default="gemini-2.0-flash",
        description="Fallback model if primary is overloaded (503)",
    )
    gemini_max_retries: int = Field(
        default=6,
        description="Max retry attempts per Gemini call before fallback",
    )
    gemini_rpm: int = Field(default=10, description="Gemini requests per minute")
    gemini_tpm: int = Field(default=250_000, description="Gemini tokens per minute")
    gemini_rpd: int = Field(default=250, description="Gemini requests per day")

    # Groq settings
    groq_model: str = Field(
        default="llama-3.3-70b-versatile",
        description="Groq model to use",
    )
    groq_rpm: int = Field(default=30, description="Groq requests per minute")
    groq_tpm: int = Field(default=12_000, description="Groq tokens per minute")
    groq_rpd: int = Field(default=1_000, description="Groq requests per day")

    # Verification settings
    verification_batch_size: int = Field(
        default=3,
        description="Number of LoD entries to verify per Groq call",
    )

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}
