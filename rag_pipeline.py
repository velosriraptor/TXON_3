"""
Retrieval-Augmented Generation (RAG) and Gemini AI pipeline for DocuMind AI.

This module handles:
1. Loading and validating the Gemini API key from `.env` or environment variables.
2. Indexing document chunks and retrieving the most relevant passages for a question.
3. Answering questions strictly using retrieved document context.
4. Generating a concise document summary and bulleted key takeaways.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Sequence

import numpy as np
from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from document_processor import DocumentChunk, ProcessedDocument

DEFAULT_MODEL_NAME = "gemini-3.5-flash-lite"
INSUFFICIENT_INFO_RESPONSE = (
    "The uploaded document does not contain sufficient information to answer this question."
)
MAX_INSIGHT_CHARS = 90_000
PLACEHOLDER_KEYS = {
    "",
    "your_gemini_api_key_here",
    "your-gemini-api-key-here",
    "your_api_key_here",
    "paste_your_api_key_here",
}

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "could", "did",
    "do", "does", "for", "from", "had", "has", "have", "how", "i", "in",
    "is", "it", "its", "may", "might", "more", "of", "on", "or", "should",
    "that", "the", "their", "them", "there", "these", "they", "this", "those",
    "to", "was", "we", "were", "what", "when", "where", "which", "who", "why",
    "will", "with", "would", "you", "your", "about", "explain", "tell", "me",
}


class APIKeyConfigError(Exception):
    """Raised when the Gemini API key is missing or still set to a placeholder."""


class GeminiServiceError(Exception):
    """Raised when a Gemini API call fails due to authentication, quota, or network issues."""


@dataclass(frozen=True)
class RetrievedPassage:
    """A document chunk paired with its relevance score."""

    chunk: DocumentChunk
    score: float


@dataclass
class QAResponse:
    """Structured response returned by the Q&A pipeline."""

    answer: str
    sources: list[RetrievedPassage] = field(default_factory=list)
    has_answer: bool = True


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


def _tokenize(text: str) -> set[str]:
    """Extract lowercase alphanumeric tokens excluding common stop words."""
    tokens = set(re.findall(r"[a-zA-Z0-9]+", text.lower()))
    meaningful = {tok for tok in tokens if tok not in _STOPWORDS and len(tok) > 1}
    return meaningful or tokens


class DocumentRetriever:
    """Retrieves the most relevant chunks from a processed document using TF-IDF + keyword overlap."""

    def __init__(self, chunks: Sequence[DocumentChunk]) -> None:
        if not chunks:
            raise ValueError("Cannot initialize DocumentRetriever with empty chunks.")
        self.chunks = list(chunks)
        self.chunk_tokens = [_tokenize(chunk.text) for chunk in self.chunks]
        self.vectorizer, self.tfidf_matrix = self._build_tfidf_index(self.chunks)

    @staticmethod
    def _build_tfidf_index(chunks: Sequence[DocumentChunk]):
        texts = [chunk.text for chunk in chunks]
        # Try English stop words + bigrams first; fall back if vocabulary is too small.
        for stop_words, ngram_range in (("english", (1, 2)), (None, (1, 1))):
            try:
                vectorizer = TfidfVectorizer(
                    lowercase=True,
                    stop_words=stop_words,
                    ngram_range=ngram_range,
                )
                matrix = vectorizer.fit_transform(texts)
                if matrix.shape[1] > 0:
                    return vectorizer, matrix
            except ValueError:
                continue
        return None, None

    def retrieve(self, query: str, top_k: int = 4) -> list[RetrievedPassage]:
        """Rank document chunks by combined TF-IDF cosine similarity and token overlap."""
        cleaned_query = query.strip()
        if not cleaned_query:
            return []

        if self.vectorizer is not None and self.tfidf_matrix is not None:
            query_vec = self.vectorizer.transform([cleaned_query])
            tfidf_scores = cosine_similarity(query_vec, self.tfidf_matrix).flatten()
        else:
            tfidf_scores = np.zeros(len(self.chunks), dtype=float)

        query_tokens = _tokenize(cleaned_query)
        overlap_scores = np.zeros(len(self.chunks), dtype=float)
        if query_tokens:
            for idx, chunk_toks in enumerate(self.chunk_tokens):
                if chunk_toks:
                    overlap_scores[idx] = len(query_tokens & chunk_toks) / len(query_tokens)

        combined_scores = (0.7 * tfidf_scores) + (0.3 * overlap_scores)
        ranked_indices = np.argsort(combined_scores)[::-1][:top_k]

        return [
            RetrievedPassage(chunk=self.chunks[idx], score=float(combined_scores[idx]))
            for idx in ranked_indices
        ]


def _build_contextual_search_query(
    question: str,
    chat_history: Sequence[dict] | None,
) -> str:
    """
    Enrich follow-up questions that rely on pronouns/context with the prior user question
    so retrieval stays on-topic across multi-turn chats.
    """
    if not chat_history:
        return question

    question_tokens = _tokenize(question)
    referential_words = {"it", "its", "this", "that", "they", "them", "those", "these", "he", "she"}
    raw_words = set(re.findall(r"[a-zA-Z]+", question.lower()))

    needs_prior_context = len(question_tokens) <= 3 or bool(raw_words & referential_words)
    if not needs_prior_context:
        return question

    prior_user_messages = [
        msg["content"]
        for msg in chat_history
        if msg.get("role") == "user" and msg.get("content")
    ]
    if not prior_user_messages:
        return question

    return f"{question} {prior_user_messages[-1]}"


def _format_context_block(passages: Sequence[RetrievedPassage]) -> str:
    """Format retrieved chunks into clearly labeled context passages for the prompt."""
    formatted_parts = []
    for passage in passages:
        chunk = passage.chunk
        formatted_parts.append(
            f"[Passage #{chunk.chunk_id} | {chunk.source_label}]\n{chunk.text}"
        )
    return "\n\n---\n\n".join(formatted_parts)


def _format_recent_history(chat_history: Sequence[dict] | None, max_turns: int = 6) -> str:
    """Format recent conversation messages while excluding system placeholders."""
    if not chat_history:
        return "No previous conversation."

    recent = chat_history[-max_turns:]
    lines = []
    for msg in recent:
        role = "User" if msg.get("role") == "user" else "Assistant"
        content = str(msg.get("content", "")).strip()
        if content:
            lines.append(f"{role}: {content}")
    return "\n".join(lines) if lines else "No previous conversation."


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
    """Coordinates retrieval and strictly grounded Gemini responses for a document."""

    def __init__(
        self,
        document: ProcessedDocument,
        api_key: str | None = None,
        model_name: str | None = None,
    ) -> None:
        self.document = document
        self.retriever = DocumentRetriever(document.chunks)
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

    def answer_question(
        self,
        question: str,
        chat_history: Sequence[dict] | None = None,
        top_k: int = 6,
    ) -> QAResponse:
        """
        Answer a user question strictly using retrieved passages from the document.

        Returns QAResponse with the exact insufficient-information message when
        the uploaded document does not contain the answer.
        """
        cleaned_question = question.strip()
        if not cleaned_question:
            raise ValueError("Question cannot be empty.")

        search_query = _build_contextual_search_query(cleaned_question, chat_history)
        retrieved = self.retriever.retrieve(search_query, top_k=top_k)

        # Keep passages with positive similarity; if none matched lexically (e.g. a broad
        # meta-question like "What is this document about?"), fall back to top chunks so the
        # LLM can still verify against the document and reject unrelated questions cleanly.
        relevant_passages = [p for p in retrieved if p.score > 0.0]
        context_passages = relevant_passages if relevant_passages else retrieved[: min(3, len(retrieved))]

        # For broad document-level questions ("main idea", "summarize", "overview", etc.),
        # ensure opening chunks (e.g. Page 1/2 introduction) are also present in context.
        lowered_q = cleaned_question.lower()
        is_broad_overview = any(
            phrase in lowered_q
            for phrase in (
                "main idea",
                "main topic",
                "this document",
                "this chapter",
                "this file",
                "summarize",
                "summary",
                "overview",
                "takeaway",
                "about",
            )
        )
        if is_broad_overview:
            existing_ids = {p.chunk.chunk_id for p in context_passages}
            intro_passages = [
                RetrievedPassage(chunk=chunk, score=max(0.15, context_passages[0].score if context_passages else 0.15))
                for chunk in self.retriever.chunks[:2]
                if chunk.chunk_id not in existing_ids
            ]
            if intro_passages:
                context_passages = (intro_passages + context_passages)[:top_k]
                relevant_passages = context_passages

        system_instruction = (
            "You are DocuMind AI, a strictly grounded document assistant.\n"
            "Rules you MUST follow:\n"
            "1. Answer ONLY using the facts explicitly stated in the <document_context> passages.\n"
            "2. NEVER use outside knowledge, general trivia, assumptions, or extrapolation.\n"
            "3. Use <conversation_history> only to understand follow-up references (such as 'it' or 'that'), "
            "never as a license to bring in external information.\n"
            "4. If the <document_context> does not contain enough information to answer the user's question "
            "accurately and completely, you MUST reply with EXACTLY this sentence and nothing else:\n"
            f"{INSUFFICIENT_INFO_RESPONSE}"
        )

        prompt = (
            f"<document_name>{self.document.filename}</document_name>\n\n"
            f"<document_context>\n{_format_context_block(context_passages)}\n</document_context>\n\n"
            f"<conversation_history>\n{_format_recent_history(chat_history)}\n</conversation_history>\n\n"
            f"<user_question>\n{cleaned_question}\n</user_question>"
        )

        answer = self._call_gemini(prompt=prompt, system_instruction=system_instruction, temperature=0.1)

        if INSUFFICIENT_INFO_RESPONSE.lower() in answer.lower():
            return QAResponse(
                answer=INSUFFICIENT_INFO_RESPONSE,
                sources=[],
                has_answer=False,
            )

        return QAResponse(
            answer=answer,
            sources=relevant_passages if relevant_passages else context_passages,
            has_answer=True,
        )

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
