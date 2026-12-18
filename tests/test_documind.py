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
    INSUFFICIENT_INFO_RESPONSE,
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
    objects.append(b"")  # placeholder for /Pages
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

    # Every chunk must point to exact character offsets inside its book page.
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
            "Page three explains retrieval augmented generation and chunk overlap.",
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
    assert "retrieval augmented generation" in doc.chunks[1].text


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


def test_retrieval_and_qa_grounded_vs_unavailable():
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

    retrieved = pipeline.retriever.retrieve("How do solar panels generate electrical energy?", top_k=2)
    assert retrieved[0].chunk.page_number == 1
    assert retrieved[0].score > 0

    mock_client = MagicMock()
    with patch("rag_pipeline.genai.Client", return_value=mock_client):
        mock_client.models.generate_content.return_value = SimpleNamespace(
            text="Solar panels convert sunlight into electricity using photovoltaic cells."
        )
        qa_ok = pipeline.answer_question("How do solar panels work?")
        assert qa_ok.has_answer is True
        assert "photovoltaic cells" in qa_ok.answer
        assert len(qa_ok.sources) >= 1

        called_kwargs = mock_client.models.generate_content.call_args.kwargs
        assert "ONLY using the facts explicitly stated" in called_kwargs["config"].system_instruction

        mock_client.models.generate_content.return_value = SimpleNamespace(
            text=INSUFFICIENT_INFO_RESPONSE
        )
        qa_missing = pipeline.answer_question("Who won the 2022 FIFA World Cup?")
        assert qa_missing.has_answer is False
        assert qa_missing.answer == INSUFFICIENT_INFO_RESPONSE
        assert qa_missing.sources == []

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
        # Ignore URL fragments or non-color references; none should have hex/rgb colors.
        matches = color_pattern.findall(source)
        assert matches == [], f"Found hard-coded colors in {rel_path}: {matches}"


def test_book_html_builds_for_both_themes():
    pdf_bytes = build_valid_pdf_bytes(["First page text.", "Second page text."])
    doc = process_uploaded_file(io.BytesIO(pdf_bytes), filename="book_test.pdf")

    for theme_name, expected_bg in (("dark", "#0A0C11"), ("light", "#F6F7FB")):
        html_out = build_book_html(
            pages=doc.pages,
            filename=doc.filename,
            file_type=doc.file_type,
            doc_hash=doc.file_hash,
            highlights={2: [{"start_char": 0, "end_char": 6, "snippet": "Second", "active": True, "citation_num": 1}]},
            theme=theme_name,
            from_page=1,
            target_pages=[2],
            rest_page=2,
            flip_id=2,
            mode="traverse",
            status_label="Traversing...",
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


def test_streamlit_split_pane_app_interactions(monkeypatch):
    """Verify empty state, theme toggle persistence, Q&A traversal, citation click, and cached insights."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key")
    app_path = PROJECT_ROOT / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=15)
    at.run()
    assert not at.exception
    assert at.session_state["theme"] == "dark"

    # Empty state suggestion chips must be disabled until a document loads.
    disabled_chips = [b for b in at.button if b.label in {"Summarize this document", "List the key takeaways", "What are the deadlines?"}]
    assert len(disabled_chips) == 3
    assert all(b.disabled for b in disabled_chips)

    # Toggle Dark -> Light on empty state.
    theme_btn = [b for b in at.button if b.label == "Light"][0]
    theme_btn.click().run()
    assert not at.exception
    assert at.session_state["theme"] == "light"

    # Load a 2-page PDF document into session state.
    pdf_bytes = build_valid_pdf_bytes(
        [
            "Page one introduces DocuMind AI and project milestones.",
            "Page two specifies that the final deadline is October 15.",
        ]
    )
    doc = process_uploaded_file(io.BytesIO(pdf_bytes), filename="syllabus.pdf")
    pipeline = DocuMindRAGPipeline(doc, api_key="test-fake-key")

    mock_client = MagicMock()

    def fake_generate_content(**kwargs):
        prompt = kwargs.get("contents", "")
        if "generate a clear, well-structured summary" in prompt.lower():
            return SimpleNamespace(text="Concise summary of syllabus.pdf.")
        if "extract the key takeaways" in prompt.lower():
            return SimpleNamespace(text="- Introduces DocuMind AI.\n- Deadline is October 15.")
        if "mars" in prompt.lower():
            return SimpleNamespace(text=INSUFFICIENT_INFO_RESPONSE)
        return SimpleNamespace(text="The final deadline is October 15.")

    mock_client.models.generate_content.side_effect = fake_generate_content

    with patch("rag_pipeline.genai.Client", return_value=mock_client):
        at.session_state["doc_ready"] = True
        at.session_state["processed_doc"] = doc
        at.session_state["doc_hash"] = doc.file_hash
        at.session_state["doc_cache"] = {doc.file_hash: {"doc": doc, "pipeline": pipeline}}
        at.session_state["last_attempted_hash"] = doc.file_hash
        at.session_state["rag_pipeline"] = pipeline
        at.session_state["book"] = {
            "current_page": 1,
            "from_page": 1,
            "target_pages": [1],
            "active_source": None,
            "flip_id": 1,
            "rendered_flip_id": -1,
            "mode": "open",
            "status_label": "Opened 2 pages",
        }
        at.run()
        assert not at.exception

        # Ask a question answered on Page 2 -> book flips to Page 2.
        at.chat_input[0].set_value("What is the final deadline?").run()
        assert not at.exception
        assert len(at.session_state["chat_history"]) == 2
        assert "October 15" in at.session_state["chat_history"][1]["content"]
        assert at.session_state["book"]["current_page"] == 2
        flip_after_qa = at.session_state["book"]["flip_id"]

        # Toggle Light -> Dark and verify document, chat history, and current book page persist without replaying flip.
        dark_btn = [b for b in at.button if b.label == "Dark"][0]
        dark_btn.click().run()
        assert not at.exception
        assert at.session_state["theme"] == "dark"
        assert at.session_state["processed_doc"].filename == "syllabus.pdf"
        assert len(at.session_state["chat_history"]) == 2
        assert at.session_state["book"]["current_page"] == 2
        assert at.session_state["book"]["flip_id"] == flip_after_qa

        # Click citation pill to jump to Page 1 / Page 2.
        pill_buttons = [b for b in at.button if b.label.startswith("[1] Page")]
        assert len(pill_buttons) >= 1
        pill_buttons[0].click().run()
        assert not at.exception
        assert at.session_state["book"]["flip_id"] == flip_after_qa + 1

        # Ask an unanswerable question -> book does not flip.
        flip_before_missing = at.session_state["book"]["flip_id"]
        at.chat_input[0].set_value("What is the temperature on Mars?").run()
        assert not at.exception
        assert at.session_state["chat_history"][-1]["content"] == INSUFFICIENT_INFO_RESPONSE
        assert at.session_state["chat_history"][-1]["sources"] == []
        assert at.session_state["book"]["flip_id"] == flip_before_missing

        # Generate Summary and Key Takeaways once, verify cached across reruns without extra API calls.
        calls_before_summary = mock_client.models.generate_content.call_count
        summary_btn = [b for b in at.button if b.label == "Generate Summary"][0]
        summary_btn.click().run()
        assert not at.exception
        assert at.session_state["summary_text"] == "Concise summary of syllabus.pdf."
        assert mock_client.models.generate_content.call_count == calls_before_summary + 1

        # Unrelated rerun (theme toggle) must NOT regenerate summary.
        [b for b in at.button if b.label == "Light"][0].click().run()
        assert mock_client.models.generate_content.call_count == calls_before_summary + 1
        assert at.session_state["summary_text"] == "Concise summary of syllabus.pdf."

        takeaways_btn = [b for b in at.button if b.label == "Key Takeaways"][0]
        takeaways_btn.click().run()
        assert not at.exception
        assert "Deadline is October 15" in at.session_state["takeaways_text"]


def test_staged_upload_and_generate_book_flow(monkeypatch):
    """Verify PDF and TXT staging does no extraction before 'Generate book', then caches and resets cleanly."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key")
    app_path = PROJECT_ROOT / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=15)
    at.run()
    assert not at.exception
    assert at.session_state["doc_ready"] is False

    pdf_bytes = build_valid_pdf_bytes(["Page one staged content.", "Page two staged content."])

    # Stage a PDF directly via handle_uploaded_file semantics: ensure extraction/chunking do NOT run.
    with patch("app.extract_document_pages") as mock_extract, patch("app.build_processed_document") as mock_build:
        at.session_state["staged_file"] = {
            "name": "staged_doc.pdf",
            "size": len(pdf_bytes),
            "bytes": pdf_bytes,
            "hash": "hash_pdf_1",
            "page_count": 2,
            "source": "empty",
        }
        at.run()
        assert not at.exception
        mock_extract.assert_not_called()
        mock_build.assert_not_called()
        assert at.session_state["doc_ready"] is False
        assert at.session_state["processed_doc"] is None
        gen_btns = [b for b in at.button if b.label == "Generate book"]
        assert len(gen_btns) == 1

    # Click "Generate book" -> processes PDF, sets doc_ready=True, opens book once.
    gen_btns[0].click().run()
    assert not at.exception
    assert at.session_state["doc_ready"] is True
    assert at.session_state["processed_doc"].filename == "staged_doc.pdf"
    assert at.session_state["processed_doc"].page_count == 2
    assert at.session_state["book"]["flip_id"] == 1
    assert at.session_state["book"]["rendered_flip_id"] == 1

    # Theme toggle does not reprocess or replay the opening animation.
    with patch("app.extract_document_pages") as mock_extract_rerun:
        [b for b in at.button if b.label == "Light"][0].click().run()
        mock_extract_rerun.assert_not_called()
        assert at.session_state["doc_ready"] is True
        assert at.session_state["book"]["flip_id"] == 1

    # Now stage a TXT file and verify previous doc_ready/book/caches reset before clicking Generate book.
    txt_bytes = b"Hello from a staged TXT document.\n\nSecond paragraph."
    at.session_state["doc_ready"] = False
    at.session_state["doc_cache"] = {}
    at.session_state["processed_doc"] = None
    at.session_state["rag_pipeline"] = None
    at.session_state["chat_history"] = []
    at.session_state["summary_text"] = None
    at.session_state["takeaways_text"] = None
    at.session_state["staged_file"] = {
        "name": "staged_notes.txt",
        "size": len(txt_bytes),
        "bytes": txt_bytes,
        "hash": "hash_txt_2",
        "page_count": None,
        "source": "replace",
    }
    at.run()
    assert not at.exception
    assert at.session_state["doc_ready"] is False
    [b for b in at.button if b.label == "Generate book"][0].click().run()
    assert not at.exception
    assert at.session_state["doc_ready"] is True
    assert at.session_state["processed_doc"].filename == "staged_notes.txt"
    assert at.session_state["processed_doc"].file_type == "txt"
