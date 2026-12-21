"""Automated test suite for DocuMind AI."""

from __future__ import annotations

import io
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from google.genai import errors as genai_errors
from streamlit.testing.v1 import AppTest

from document_processor import DocumentProcessingError, process_uploaded_file
from rag_pipeline import (
    APIKeyConfigError,
    DocuMindRAGPipeline,
    GeminiServiceError,
    get_gemini_api_key,
)
from ui.book import build_book_html
from ui.theme import widget_overrides_css

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def build_valid_pdf_bytes(pages_text: list[str]) -> bytes:
    """Create a minimal valid multi-page PDF with extractable text for PyPDF."""
    objects: list[bytes] = []

    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    page_ids: list[int] = []
    for text in pages_text:
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream_data = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
        content_id = len(objects) + 1
        objects.append(
            f"<< /Length {len(stream_data)} >>\nstream\n".encode("latin-1")
            + stream_data
            + b"\nendstream"
        )
        page_id = len(objects) + 1
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>".encode("latin-1")
        )
        page_ids.append(page_id)

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[1] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("latin-1")

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj_num, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{obj_num} 0 obj\n".encode("latin-1"))
        pdf.extend(body)
        pdf.extend(b"\nendobj\n")

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "latin-1"
        )
    )
    return bytes(pdf)


def test_txt_upload_pagination_and_chunk_offsets():
    para_a = "Python is widely used for generative AI applications and data science. " * 22
    para_b = "Streamlit turns Python scripts into interactive web dashboards rapidly. " * 20
    sample_text = f"DocuMind AI Overview.\n\n{para_a.strip()}\n\n{para_b.strip()}"

    stream = io.BytesIO(sample_text.encode("utf-8"))
    stream.name = "notes.txt"

    doc = process_uploaded_file(stream, chunk_size=400, chunk_overlap=80, txt_page_size=1800)

    assert doc.filename == "notes.txt"
    assert doc.file_type == "txt"
    assert doc.page_count >= 2
    assert len(doc.pages) == doc.page_count
    assert doc.word_count > 100
    assert len(doc.chunks) >= 4
    assert "DocuMind AI Overview" in doc.full_text

    pages_by_num = {p.page_number: p for p in doc.pages}
    for chunk in doc.chunks:
        assert chunk.page_number in pages_by_num
        page_text = pages_by_num[chunk.page_number].text
        assert page_text[chunk.start_char:chunk.end_char] == chunk.text
        assert chunk.paragraph_index >= 1


def test_pdf_upload_multipage_and_blank_page_preservation():
    pdf_bytes = build_valid_pdf_bytes(
        [
            "Page one covers neural networks and gradient descent optimization.",
            "",
            "Page three explains document summaries and key takeaways.",
        ]
    )
    stream = io.BytesIO(pdf_bytes)
    stream.name = "lecture_notes.pdf"

    doc = process_uploaded_file(stream)

    assert doc.filename == "lecture_notes.pdf"
    assert doc.file_type == "pdf"
    assert doc.page_count == 3
    assert doc.pages[1].is_empty is True
    assert len(doc.chunks) == 2
    assert doc.chunks[0].page_number == 1
    assert "gradient descent" in doc.chunks[0].text
    assert doc.chunks[1].page_number == 3
    assert "key takeaways" in doc.chunks[1].text


@pytest.mark.parametrize(
    ("filename", "payload", "expected_fragment"),
    [
        ("empty.txt", b"", "empty"),
        ("whitespace.txt", b"   \n\t\n  ", "empty"),
        ("unsupported.docx", b"hello", "Unsupported file type"),
        ("corrupt.pdf", b"%PDF-1.4\nnot-a-valid-pdf-body", "corrupted"),
        ("binary.txt", b"\x89PNG\r\n\x1a\n\x00\x00\x00IHDR", "binary or corrupted"),
    ],
)
def test_invalid_files_raise_clean_errors(filename: str, payload: bytes, expected_fragment: str):
    stream = io.BytesIO(payload)
    stream.name = filename

    with pytest.raises(DocumentProcessingError) as exc_info:
        process_uploaded_file(stream)

    assert expected_fragment.lower() in str(exc_info.value).lower()


def test_summary_and_key_takeaways_generation():
    pdf_bytes = build_valid_pdf_bytes(
        [
            "Solar panels convert sunlight directly into electrical energy using photovoltaic cells.",
            "Wind turbines generate electricity when moving air spins aerodynamic rotor blades.",
        ]
    )
    stream = io.BytesIO(pdf_bytes)
    stream.name = "renewables.pdf"
    doc = process_uploaded_file(stream)

    pipeline = DocuMindRAGPipeline(doc, api_key="test-fake-key")

    mock_client = MagicMock()
    with patch("rag_pipeline.genai.Client", return_value=mock_client):
        mock_client.models.generate_content.return_value = SimpleNamespace(
            text="Summary: The document explains solar photovoltaic cells and wind turbines."
        )
        summary = pipeline.generate_summary()
        assert "solar" in summary.lower()

        mock_client.models.generate_content.return_value = SimpleNamespace(
            text="- Solar panels use photovoltaic cells.\n- Wind turbines use rotor blades."
        )
        takeaways = pipeline.generate_key_takeaways()
        assert "- " in takeaways


def test_api_key_validation_and_error_handling(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr("rag_pipeline.load_dotenv", lambda **kwargs: False)

    with pytest.raises(APIKeyConfigError):
        get_gemini_api_key()

    monkeypatch.setenv("GEMINI_API_KEY", "your_gemini_api_key_here")
    with pytest.raises(APIKeyConfigError):
        get_gemini_api_key()

    doc = process_uploaded_file(io.BytesIO(b"Sample content for API error testing."), filename="sample.txt")
    pipeline = DocuMindRAGPipeline(doc, api_key="bad-key")

    mock_client = MagicMock()
    with patch("rag_pipeline.genai.Client", return_value=mock_client):
        mock_client.models.generate_content.side_effect = genai_errors.APIError(
            401, {"error": {"message": "API_KEY_INVALID"}}, None
        )
        with pytest.raises(GeminiServiceError) as auth_err:
            pipeline.generate_summary()
        assert "invalid or unauthorized gemini api key" in str(auth_err.value).lower()

        mock_client.models.generate_content.side_effect = genai_errors.APIError(
            429, {"error": {"message": "RESOURCE_EXHAUSTED"}}, None
        )
        with pytest.raises(GeminiServiceError) as quota_err:
            pipeline.generate_key_takeaways()
        assert "rate limit or quota exceeded" in str(quota_err.value).lower()


def test_no_hardcoded_colors_outside_theme_module():
    color_pattern = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(")
    for rel_path in ("app.py", "ui/layout.py", "ui/book.py"):
        source = (PROJECT_ROOT / rel_path).read_text(encoding="utf-8")
        matches = color_pattern.findall(source)
        assert matches == [], f"Found hard-coded colors in {rel_path}: {matches}"


def test_no_removed_chat_symbols_remain():
    forbidden = ("chat_history", "pending_chat_question", "answer_question", "flip_id", "target_pages", "active_source")
    for rel_path in ("app.py", "ui/layout.py", "ui/book.py", "rag_pipeline.py"):
        source = (PROJECT_ROOT / rel_path).read_text(encoding="utf-8")
        for sym in forbidden:
            assert sym not in source, f"Found removed symbol '{sym}' in {rel_path}"


def test_book_html_builds_for_both_themes():
    pdf_bytes = build_valid_pdf_bytes(["First page text.", "Second page text."])
    doc = process_uploaded_file(io.BytesIO(pdf_bytes), filename="book_test.pdf")

    for theme_name, expected_bg in (("dark", "#0A0C11"), ("light", "#F6F7FB")):
        html_out = build_book_html(
            pages=doc.pages,
            filename=doc.filename,
            file_type=doc.file_type,
            doc_hash=doc.file_hash,
            theme=theme_name,
            current_page=1,
            mode="open",
            status_label="Opened 2 pages",
        )
        assert expected_bg in html_out
        assert "book_test.pdf" in html_out
        assert "No extractable text on this page" in html_out


def test_widget_overrides_css_covers_dark_and_light():
    dark_css = widget_overrides_css("dark")
    light_css = widget_overrides_css("light")

    for css, dropzone_bg, surface_bg in (
        (dark_css, "#0F1218", "#11141B"),
        (light_css, "#F3F4FA", "#FFFFFF"),
    ):
        assert "!important" in css
        assert dropzone_bg in css
        assert surface_bg in css
        assert '[data-testid="stFileUploaderDropzone"]' in css
        assert '[data-testid="stFileUploaderFile"]' in css
        assert '[data-testid="stPopover"] button' in css
        assert 'button[data-testid="stPopoverButton"]' in css
        assert '[data-testid="stExpander"] details' in css
        assert '[data-testid="stPopoverBody"]' in css
        assert '[data-testid="stAlert"]' in css
        assert '[data-testid="stAlertContainer"]' in css
        assert '.stApp [data-testid="stPopoverBody"]' not in css


def test_streamlit_summary_and_takeaways_workspace(monkeypatch):
    """Verify empty state, staged Generate book flow, cached Summary/Key takeaways, and theme toggles."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key")
    app_path = PROJECT_ROOT / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=15)
    at.run()
    assert not at.exception
    assert at.session_state["theme"] == "dark"
    assert len(at.chat_input) == 0

    empty_copy = " ".join(m.value for m in at.markdown)
    assert "Upload a PDF or text file, read it as a book, and get a summary and key takeaways." in empty_copy

    # Toggle Dark -> Light on empty state.
    [b for b in at.button if b.label == "Light"][0].click().run()
    assert not at.exception
    assert at.session_state["theme"] == "light"

    # Stage a 2-page PDF and verify no extraction occurs before clicking Generate book.
    pdf_bytes = build_valid_pdf_bytes(
        [
            "Page one introduces DocuMind AI and project milestones.",
            "Page two specifies that the final deadline is October 15.",
        ]
    )
    with patch("app.extract_document_pages") as mock_extract, patch("app.build_processed_document") as mock_build:
        at.session_state["staged_file"] = {
            "name": "syllabus.pdf",
            "size": len(pdf_bytes),
            "bytes": pdf_bytes,
            "hash": "hash_syllabus",
            "page_count": 2,
            "source": "empty",
        }
        at.run()
        assert not at.exception
        mock_extract.assert_not_called()
        mock_build.assert_not_called()
        gen_btn = [b for b in at.button if b.label == "Generate book"][0]

    # Click Generate book -> builds document & opens book once.
    gen_btn.click().run()
    assert not at.exception
    assert at.session_state["doc_ready"] is True
    assert at.session_state["processed_doc"].filename == "syllabus.pdf"
    assert at.session_state["book"]["mode"] == "idle"
    assert [t.label for t in at.tabs] == ["Summary", "Key takeaways"]

    mock_client = MagicMock()

    def fake_generate_content(**kwargs):
        prompt = kwargs.get("contents", "")
        if "generate a clear, well-structured summary" in prompt.lower():
            return SimpleNamespace(text="Concise summary of syllabus.pdf.")
        return SimpleNamespace(text="- Introduces DocuMind AI.\n- Deadline is October 15.")

    mock_client.models.generate_content.side_effect = fake_generate_content

    with patch("rag_pipeline.genai.Client", return_value=mock_client):
        # Generate Summary once, verify cached across reruns without calling Gemini again.
        summary_btn = [b for b in at.button if b.label == "Generate summary"][0]
        summary_btn.click().run()
        assert not at.exception
        assert at.session_state["summary_text"] == "Concise summary of syllabus.pdf."
        assert mock_client.models.generate_content.call_count == 1
        assert len([b for b in at.button if b.label == "Regenerate"]) >= 1

        # Toggle Light -> Dark and verify document, book page, and cached summary persist without regenerating.
        [b for b in at.button if b.label == "Dark"][0].click().run()
        assert not at.exception
        assert at.session_state["theme"] == "dark"
        assert at.session_state["processed_doc"].filename == "syllabus.pdf"
        assert at.session_state["summary_text"] == "Concise summary of syllabus.pdf."
        assert mock_client.models.generate_content.call_count == 1

        # Generate Key takeaways once and verify cached.
        takeaways_btn = [b for b in at.button if b.label == "Generate key takeaways"][0]
        takeaways_btn.click().run()
        assert not at.exception
        assert "Deadline is October 15" in at.session_state["takeaways_text"]
        assert mock_client.models.generate_content.call_count == 2
