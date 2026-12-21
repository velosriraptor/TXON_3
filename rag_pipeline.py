"""
Gemini AI document insights pipeline for DocuMind AI.

This module handles:
1. Loading and validating the Gemini API key from `.env`, environment variables, or Streamlit secrets.
2. Selecting representative document text for large files.
3. Generating a concise document summary and bulleted key takeaways strictly from the document.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from document_processor import ProcessedDocument

DEFAULT_MODEL_NAME = "gemini-3.5-flash-lite"
MAX_INSIGHT_CHARS = 90_000
PLACEHOLDER_KEYS = {
    "",
    "your_gemini_api_key_here",
    "your-gemini-api-key-here",
    "your_api_key_here",
    "paste_your_api_key_here",
}


class APIKeyConfigError(Exception):
    """Raised when the Gemini API key is missing or still set to a placeholder."""


class GeminiServiceError(Exception):
    """Raised when a Gemini API call fails due to authentication, quota, or network issues."""


def _read_streamlit_secret(key_name: str) -> str:
    """Safely read an optional secret when running on Streamlit Community Cloud."""
    try:
        import streamlit as st

        if key_name in st.secrets:
            return str(st.secrets[key_name]).strip()
    except Exception:
        pass
    return ""


def get_gemini_api_key() -> str:
    """
    Load the Gemini API key from `.env`, environment variables, or Streamlit secrets.

    Raises APIKeyConfigError if missing or unconfigured.
    """
    load_dotenv(override=False)

    api_key = (
        os.getenv("GEMINI_API_KEY", "").strip()
        or os.getenv("GOOGLE_API_KEY", "").strip()
        or _read_streamlit_secret("GEMINI_API_KEY")
        or _read_streamlit_secret("GOOGLE_API_KEY")
    )

    if not api_key or api_key.lower() in PLACEHOLDER_KEYS:
        raise APIKeyConfigError(
            "Gemini API key is missing. Add `GEMINI_API_KEY=your_actual_key` to your `.env` file "
            "(or Streamlit Secrets when deployed) and reload the app."
        )
    return api_key


def is_api_key_configured() -> tuple[bool, str]:
    """Check whether a valid-looking API key is configured without exposing the key."""
    try:
        get_gemini_api_key()
        return True, "Gemini API key detected"
    except APIKeyConfigError as exc:
        return False, str(exc)


def get_configured_model_name() -> str:
    """Return the configured Gemini model name or the default supported model."""
    load_dotenv(override=False)
    model = os.getenv("GEMINI_MODEL", "").strip() or _read_streamlit_secret("GEMINI_MODEL")
    return model or DEFAULT_MODEL_NAME


def _select_text_for_insights(document: ProcessedDocument, max_chars: int = MAX_INSIGHT_CHARS) -> str:
    """
    Return the full document text when within budget, or evenly sampled chunks
    spanning the entire document for very large files.
    """
    if len(document.full_text) <= max_chars:
        return document.full_text

    chunks = document.chunks
    selected: list[str] = []
    total_chars = 0
    step = max(1, len(chunks) // max(1, (max_chars // 1200)))

    for idx in range(0, len(chunks), step):
        chunk = chunks[idx]
        block = f"[{chunk.source_label}]\n{chunk.text}"
        if total_chars + len(block) > max_chars:
            break
        selected.append(block)
        total_chars += len(block) + 2

    return "\n\n".join(selected)


class DocuMindRAGPipeline:
    """Coordinates strictly document-grounded Gemini summaries and key takeaways."""

    def __init__(
        self,
        document: ProcessedDocument,
        api_key: str | None = None,
        model_name: str | None = None,
    ) -> None:
        self.document = document
        self._explicit_api_key = api_key
        self.model_name = model_name or get_configured_model_name()

    def _create_client(self) -> genai.Client:
        key = self._explicit_api_key or get_gemini_api_key()
        return genai.Client(api_key=key)

    def _call_gemini(
        self,
        prompt: str,
        system_instruction: str,
        temperature: float = 0.2,
    ) -> str:
        """Invoke the Gemini API and translate API/network errors into clear messages."""
        client = self._create_client()
        config = genai_types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
        )

        try:
            response = client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=config,
            )
        except genai_errors.APIError as exc:
            message = str(exc)
            lowered = message.lower()
            code = getattr(exc, "code", None)

            if code in (400, 401, 403) or "api key" in lowered or "api_key_invalid" in lowered or "permission" in lowered:
                raise GeminiServiceError(
                    "Invalid or unauthorized Gemini API key. Please check `GEMINI_API_KEY` in your `.env` file."
                ) from exc
            if code == 429 or "quota" in lowered or "rate limit" in lowered or "resource_exhausted" in lowered:
                raise GeminiServiceError(
                    "Gemini API rate limit or quota exceeded. Please wait a moment and try again."
                ) from exc
            if code == 404 or "not found" in lowered:
                raise GeminiServiceError(
                    f"Gemini model '{self.model_name}' is unavailable. Check `GEMINI_MODEL` in `.env`."
                ) from exc
            raise GeminiServiceError(f"Gemini API error: {message}") from exc
        except Exception as exc:
            raise GeminiServiceError(
                f"Unable to connect to the Gemini API ({exc}). Please check your internet connection and try again."
            ) from exc

        text = (getattr(response, "text", None) or "").strip()
        if not text:
            raise GeminiServiceError(
                "Gemini returned an empty response. Please try rephrasing your request."
            )
        return text


    def generate_summary(self) -> str:
        """Generate a clear, concise summary covering main topics and important information."""
        document_excerpt = _select_text_for_insights(self.document)
        system_instruction = (
            "You are DocuMind AI. Summarize the uploaded document accurately and concisely.\n"
            "Use ONLY information explicitly present in the provided document text. "
            "Do not invent or add external facts. Organize the summary clearly with a brief overview "
            "and a short breakdown of the main topics covered."
        )
        prompt = (
            f"Document Name: {self.document.filename}\n\n"
            f"Document Content:\n{document_excerpt}\n\n"
            "Generate a clear, well-structured summary of this document including its main topics "
            "and most important information."
        )
        return self._call_gemini(prompt=prompt, system_instruction=system_instruction, temperature=0.2)

    def generate_key_takeaways(self) -> str:
        """Extract the most important points from the document as easy-to-read bullet points."""
        document_excerpt = _select_text_for_insights(self.document)
        system_instruction = (
            "You are DocuMind AI. Extract the key takeaways strictly from the provided document text.\n"
            "Do not invent or assume facts not stated in the document. Present 5 to 8 concise, "
            "easy-to-read Markdown bullet points highlighting the most important facts, findings, or ideas."
        )
        prompt = (
            f"Document Name: {self.document.filename}\n\n"
            f"Document Content:\n{document_excerpt}\n\n"
            "Extract the key takeaways as clean Markdown bullet points."
        )
        return self._call_gemini(prompt=prompt, system_instruction=system_instruction, temperature=0.2)
