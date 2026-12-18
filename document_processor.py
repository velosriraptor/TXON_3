"""
Document processing utilities for DocuMind AI.

This module handles:
1. Validating uploaded PDF and TXT files (empty, corrupted, unsupported).
2. Extracting and cleaning text using PyPDF (for PDF) and UTF-8/fallback decoding (for TXT).
3. Paginating documents into book pages (1 per PDF page; ~1,800 chars on boundaries for TXT).
4. Splitting pages into overlapping chunks while preserving page numbers, paragraph indices,
   and exact character offsets within each page.
"""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

import pdfplumber
from pypdf import PdfReader
from pypdf.errors import PdfReadError

SUPPORTED_EXTENSIONS = {".pdf", ".txt"}
DEFAULT_CHUNK_SIZE = 1000
DEFAULT_CHUNK_OVERLAP = 200
DEFAULT_TXT_PAGE_SIZE = 1800


class DocumentProcessingError(Exception):
    """Raised when an uploaded document cannot be validated or extracted."""


@dataclass(frozen=True)
class BookPage:
    """Represents a single page in the Document Book viewer."""

    page_number: int
    text: str
    label: str
    is_empty: bool = False


@dataclass(frozen=True)
class DocumentChunk:
    """Represents a single overlapping chunk of document text with page offsets."""

    chunk_id: int
    text: str
    source_label: str
    page_number: int | None = None
    start_char: int = 0
    end_char: int = 0
    paragraph_index: int = 1
    char_count: int = 0


@dataclass
class ProcessedDocument:
    """Holds the extracted text, book pages, chunks, and metadata for a processed document."""

    filename: str
    file_type: str
    file_hash: str
    full_text: str
    pages: list[BookPage] = field(default_factory=list)
    chunks: list[DocumentChunk] = field(default_factory=list)
    page_count: int = 1
    word_count: int = 0
    char_count: int = 0


def clean_text(text: str) -> str:
    """Normalize whitespace and line breaks while preserving paragraph boundaries."""
    if not text:
        return ""

    # Standardize line endings across Windows/macOS/Linux files.
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    # Remove null bytes or non-printable control characters except newline/tab.
    normalized = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", normalized)

    # Clean spaces/tabs per line and collapse excessive blank lines.
    cleaned_lines = [re.sub(r"[ \t]+", " ", line).strip() for line in normalized.split("\n")]
    joined = "\n".join(cleaned_lines)
    joined = re.sub(r"\n{3,}", "\n\n", joined)
    return joined.strip()


def _clean_pdf_page_text(text: str) -> str:
    """Collapse 4+ consecutive identical characters (from overprinted headings) and normalize whitespace."""
    if not text:
        return ""
    deduped = re.sub(r"(\S)\1{3,}", r"\1", text)
    return clean_text(deduped)


def _read_bytes_and_name(file_input: BinaryIO | Path | str, filename: str | None = None) -> tuple[bytes, str]:
    """Read raw bytes and resolve the filename from a Streamlit upload, stream, or path."""
    if isinstance(file_input, (str, Path)):
        path = Path(file_input)
        resolved_name = filename or path.name
        if not path.exists() or not path.is_file():
            raise DocumentProcessingError(f"File not found: '{resolved_name}'.")
        return path.read_bytes(), resolved_name

    resolved_name = filename or getattr(file_input, "name", "")
    if not resolved_name:
        raise DocumentProcessingError("Could not determine the uploaded file name.")

    if hasattr(file_input, "seek"):
        file_input.seek(0)
    raw_bytes = file_input.read()
    if hasattr(file_input, "seek"):
        file_input.seek(0)

    if isinstance(raw_bytes, str):
        raw_bytes = raw_bytes.encode("utf-8")
    return raw_bytes, resolved_name


def _validate_extension(filename: str) -> str:
    """Validate that the file extension is .pdf or .txt and return normalized type."""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DocumentProcessingError(
            f"Unsupported file type '{ext or 'unknown'}'. Please upload a PDF (.pdf) or Text (.txt) file."
        )
    return ext.lstrip(".")


def _find_split_point(text: str, start: int, max_end: int) -> int:
    """Find a clean boundary (paragraph, sentence, or word) before max_end."""
    if max_end >= len(text):
        return len(text)

    window = text[start:max_end]
    min_acceptable = max(1, int(len(window) * 0.45))

    # Prefer natural breaks in descending order of readability.
    for separator in ("\n\n", "\n", ". ", "? ", "! ", "; ", " "):
        pos = window.rfind(separator)
        if pos >= min_acceptable:
            # Keep punctuation attached to the sentence before splitting.
            offset = len(separator) if separator in (". ", "? ", "! ", "; ") else 0
            return start + pos + offset

    return max_end


def _extract_pdf_pages(raw_bytes: bytes) -> list[BookPage]:
    """Extract cleaned text page-by-page from a PDF byte payload, preserving page numbers."""
    try:
        reader = PdfReader(io.BytesIO(raw_bytes))
    except (PdfReadError, ValueError, OSError, Exception) as exc:
        raise DocumentProcessingError(
            "The uploaded PDF appears to be corrupted or unreadable. Please try another file."
        ) from exc

    if reader.is_encrypted:
        # Attempt empty-password decryption for owner-protected PDFs; fail cleanly if user-locked.
        try:
            decrypt_result = reader.decrypt("")
            if decrypt_result == 0:
                raise DocumentProcessingError(
                    "This PDF is password-protected. Please remove the password and upload it again."
                )
        except DocumentProcessingError:
            raise
        except Exception as exc:
            raise DocumentProcessingError(
                "This PDF is encrypted and cannot be read. Please upload an unencrypted PDF."
            ) from exc

    page_count = len(reader.pages)
    if page_count == 0:
        raise DocumentProcessingError("The uploaded PDF has no pages.")

    pages: list[BookPage] = []
    has_any_text = False

    plumber_pdf = None
    try:
        plumber_pdf = pdfplumber.open(io.BytesIO(raw_bytes))
    except Exception:
        plumber_pdf = None

    try:
        for index, pypdf_page in enumerate(reader.pages, start=1):
            page_text = ""
            if plumber_pdf is not None and index - 1 < len(plumber_pdf.pages):
                try:
                    plumber_page = plumber_pdf.pages[index - 1]
                    page_text = (
                        plumber_page.dedupe_chars(tolerance=1).extract_text(
                            use_text_flow=True,
                            x_tolerance=2,
                        )
                        or ""
                    )
                except Exception:
                    page_text = ""

            if not page_text.strip():
                try:
                    page_text = pypdf_page.extract_text() or ""
                except Exception:
                    page_text = ""

            cleaned = _clean_pdf_page_text(page_text)
            if cleaned:
                has_any_text = True
            pages.append(
                BookPage(
                    page_number=index,
                    text=cleaned,
                    label=f"Page {index}",
                    is_empty=not bool(cleaned),
                )
            )
    finally:
        if plumber_pdf is not None:
            plumber_pdf.close()

    if not has_any_text:
        raise DocumentProcessingError(
            "No readable text could be extracted from this PDF. "
            "It may be an image-only/scanned PDF or an empty document."
        )

    return pages


def paginate_txt_text(text: str, page_size: int = DEFAULT_TXT_PAGE_SIZE) -> list[BookPage]:
    """Split cleaned TXT content into book pages of roughly `page_size` characters."""
    if page_size <= 0:
        raise ValueError("page_size must be a positive integer.")

    pages: list[BookPage] = []
    total_len = len(text)
    start = 0
    page_num = 1

    while start < total_len:
        max_end = min(start + page_size, total_len)
        end = _find_split_point(text, start, max_end)
        if end <= start:
            end = max_end

        page_body = text[start:end].strip()
        if page_body:
            pages.append(
                BookPage(
                    page_number=page_num,
                    text=page_body,
                    label=f"Page {page_num}",
                    is_empty=False,
                )
            )
            page_num += 1

        if end >= total_len:
            break

        next_start = end
        while next_start < total_len and text[next_start].isspace():
            next_start += 1
        start = max(start + 1, next_start)

    return pages


def _extract_txt_pages(raw_bytes: bytes, page_size: int = DEFAULT_TXT_PAGE_SIZE) -> list[BookPage]:
    """Decode, clean, and paginate text from a TXT byte payload with encoding fallbacks."""
    # Reject obvious binary payloads (e.g. an image renamed to .txt).
    if b"\x00" in raw_bytes:
        raise DocumentProcessingError(
            "The uploaded TXT file appears to contain binary or corrupted data."
        )

    decoded: str | None = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            decoded = raw_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue

    if decoded is None:
        raise DocumentProcessingError(
            "Could not decode the TXT file. Please save it using UTF-8 encoding and try again."
        )

    cleaned = clean_text(decoded)
    if not cleaned:
        raise DocumentProcessingError("The uploaded TXT file is empty or contains only whitespace.")

    return paginate_txt_text(cleaned, page_size=page_size)


def split_sections_into_chunks(
    sections: list[tuple[str, str, int | None]],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[DocumentChunk]:
    """
    Split extracted page sections into overlapping chunks with exact page character offsets.

    Each chunk stays within `chunk_size` characters where possible and overlaps
    the previous chunk by up to `chunk_overlap` characters to preserve context.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be a positive integer.")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and strictly less than chunk_size.")

    chunks: list[DocumentChunk] = []
    chunk_counter = 1

    for section_text, source_label, page_number in sections:
        text_length = len(section_text)
        start = 0

        while start < text_length:
            max_end = min(start + chunk_size, text_length)
            end = _find_split_point(section_text, start, max_end)

            # Guarantee forward progress even on unbroken long strings.
            if end <= start:
                end = max_end

            raw_slice = section_text[start:end]
            leading_ws = len(raw_slice) - len(raw_slice.lstrip())
            trailing_ws = len(raw_slice) - len(raw_slice.rstrip())
            actual_start = start + leading_ws
            actual_end = max(actual_start, end - trailing_ws)
            chunk_body = section_text[actual_start:actual_end]

            if chunk_body:
                label = source_label if page_number is not None else f"Section {chunk_counter}"
                paragraph_index = section_text[:actual_start].count("\n\n") + 1
                chunks.append(
                    DocumentChunk(
                        chunk_id=chunk_counter,
                        text=chunk_body,
                        source_label=label,
                        page_number=page_number,
                        start_char=actual_start,
                        end_char=actual_end,
                        paragraph_index=paragraph_index,
                        char_count=len(chunk_body),
                    )
                )
                chunk_counter += 1

            if end >= text_length:
                break

            next_start = max(start + 1, end - chunk_overlap)
            # Snap overlap start forward to the next word boundary if inside a word.
            if next_start < text_length and next_start > 0 and not section_text[next_start - 1].isspace():
                space_idx = section_text.find(" ", next_start, end)
                if space_idx != -1 and space_idx + 1 < end:
                    next_start = space_idx + 1
            start = next_start

    return chunks


def inspect_pdf_page_count_cheap(raw_bytes: bytes, filename: str) -> int | None:
    """Return PDF page count cheaply from the trailer without extracting text; return None for TXT or errors."""
    if Path(filename).suffix.lower() != ".pdf" or not raw_bytes:
        return None
    try:
        reader = PdfReader(io.BytesIO(raw_bytes))
        if reader.is_encrypted:
            return None
        return len(reader.pages)
    except Exception:
        return None


def extract_document_pages(
    raw_bytes: bytes,
    filename: str,
    txt_page_size: int = DEFAULT_TXT_PAGE_SIZE,
) -> tuple[str, list[BookPage]]:
    """Validate and extract paginated BookPage objects from raw PDF or TXT bytes."""
    file_type = _validate_extension(filename)

    if not raw_bytes or len(raw_bytes.strip()) == 0:
        raise DocumentProcessingError(f"The uploaded file '{filename}' is empty.")

    if file_type == "pdf":
        pages = _extract_pdf_pages(raw_bytes)
    else:
        pages = _extract_txt_pages(raw_bytes, page_size=txt_page_size)
    return file_type, pages


def build_processed_document(
    raw_bytes: bytes,
    filename: str,
    file_type: str,
    pages: list[BookPage],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> ProcessedDocument:
    """Chunk extracted BookPage objects into a ProcessedDocument."""
    non_empty_sections = [
        (page.text, page.label, page.page_number)
        for page in pages
        if not page.is_empty and page.text
    ]
    full_text = "\n\n".join(text for text, _, _ in non_empty_sections)
    chunks = split_sections_into_chunks(
        sections=non_empty_sections,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )

    if not chunks:
        raise DocumentProcessingError("No text chunks could be created from the uploaded document.")

    file_hash = hashlib.sha256(raw_bytes).hexdigest()
    word_count = len(full_text.split())

    return ProcessedDocument(
        filename=filename,
        file_type=file_type,
        file_hash=file_hash,
        full_text=full_text,
        pages=pages,
        chunks=chunks,
        page_count=len(pages),
        word_count=word_count,
        char_count=len(full_text),
    )


def process_uploaded_file(
    file_input: BinaryIO | Path | str,
    filename: str | None = None,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
    txt_page_size: int = DEFAULT_TXT_PAGE_SIZE,
) -> ProcessedDocument:
    """
    Validate, extract, paginate, clean, and chunk an uploaded PDF or TXT document.

    Raises DocumentProcessingError with a clear message if the file is empty,
    corrupted, encrypted, unsupported, or contains no readable text.
    """
    raw_bytes, resolved_name = _read_bytes_and_name(file_input, filename)
    file_type, pages = extract_document_pages(
        raw_bytes=raw_bytes,
        filename=resolved_name,
        txt_page_size=txt_page_size,
    )
    return build_processed_document(
        raw_bytes=raw_bytes,
        filename=resolved_name,
        file_type=file_type,
        pages=pages,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
