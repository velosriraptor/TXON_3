"""
DocuMind AI – Split-Pane Interactive Document Book & Grounded Q&A Assistant.

Entry point orchestrating:
- Theme state & CSS variable injection (`ui.theme`)
- Slim top bar, empty/ready state, and split-pane workspace (`ui.layout`)
- 3D open-book document viewer (`ui.book`)
- Existing PDF/TXT processing (`document_processor`) and grounded Gemini RAG (`rag_pipeline`)
"""

from __future__ import annotations

import hashlib

import streamlit as st

from document_processor import (
    DocumentProcessingError,
    ProcessedDocument,
    build_processed_document,
    extract_document_pages,
    inspect_pdf_page_count_cheap,
)
from rag_pipeline import DocuMindRAGPipeline
from ui.layout import render_empty_state, render_top_bar, render_workspace
from ui.theme import inject_theme, widget_overrides_css

st.set_page_config(
    page_title="DocuMind AI",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def _default_book_state() -> dict:
    """Return a clean initial state dictionary for the 3D book component."""
    return {
        "current_page": 1,
        "from_page": 1,
        "target_pages": [],
        "active_source": None,
        "flip_id": 0,
        "rendered_flip_id": -1,
        "mode": "idle",
        "status_label": "Ready",
    }


def init_session_state() -> None:
    """Initialize all required session state keys cleanly."""
    defaults = {
        "theme": "dark",
        "doc_ready": False,
        "staged_file": None,
        "empty_uploader_had_file": False,
        "doc_cache": {},
        "processed_doc": None,
        "doc_hash": None,
        "last_attempted_hash": None,
        "rag_pipeline": None,
        "chat_history": [],
        "summary_text": None,
        "takeaways_text": None,
        "upload_error": None,
        "pending_chat_question": None,
        "pending_insight": None,
        "book": _default_book_state(),
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def reset_document_state(clear_staged: bool = True) -> None:
    """Reset document, caches, chat history, and book state when switching or removing files."""
    st.session_state["doc_ready"] = False
    st.session_state["doc_cache"] = {}
    st.session_state["processed_doc"] = None
    st.session_state["doc_hash"] = None
    st.session_state["rag_pipeline"] = None
    st.session_state["chat_history"] = []
    st.session_state["summary_text"] = None
    st.session_state["takeaways_text"] = None
    st.session_state["pending_chat_question"] = None
    st.session_state["pending_insight"] = None
    st.session_state["book"] = _default_book_state()
    if clear_staged:
        st.session_state["staged_file"] = None


def handle_uploaded_file(uploaded_file, source: str = "empty") -> None:
    """
    Stage a newly uploaded PDF or TXT file without running extraction or indexing,
    or reset everything if the file was removed.
    """
    if uploaded_file is None:
        if source == "empty" and st.session_state.get("empty_uploader_had_file"):
            st.session_state["empty_uploader_had_file"] = False
            staged = st.session_state.get("staged_file")
            if staged is not None and staged.get("source") == "empty":
                reset_document_state(clear_staged=True)
                st.session_state["last_attempted_hash"] = None
                st.session_state["upload_error"] = None
                st.rerun()
            elif not st.session_state.get("doc_ready") and st.session_state.get("upload_error"):
                st.session_state["last_attempted_hash"] = None
                st.session_state["upload_error"] = None
                st.rerun()
        return

    if source == "empty":
        st.session_state["empty_uploader_had_file"] = True

    raw_bytes = uploaded_file.getvalue()
    candidate_hash = hashlib.sha256(f"{uploaded_file.name}:".encode("utf-8") + raw_bytes).hexdigest()

    # Ignore reruns if this exact file is already staged or already generated.
    staged = st.session_state.get("staged_file")
    if (
        (staged is not None and staged.get("hash") == candidate_hash)
        or (st.session_state.get("doc_ready") and st.session_state.get("doc_hash") == candidate_hash)
        or st.session_state.get("last_attempted_hash") == candidate_hash
    ):
        return

    st.session_state["upload_error"] = None
    reset_document_state(clear_staged=True)
    st.session_state["last_attempted_hash"] = candidate_hash

    page_count = inspect_pdf_page_count_cheap(raw_bytes, uploaded_file.name)
    st.session_state["staged_file"] = {
        "name": uploaded_file.name,
        "size": len(raw_bytes),
        "bytes": raw_bytes,
        "hash": candidate_hash,
        "page_count": page_count,
        "source": source,
    }
    st.rerun()


def generate_staged_document() -> None:
    """Process the staged PDF/TXT file step by step inside st.status and open the book."""
    staged = st.session_state.get("staged_file")
    if not staged:
        return

    candidate_hash = staged["hash"]
    doc_cache: dict = st.session_state.get("doc_cache", {})
    if candidate_hash in doc_cache:
        cached = doc_cache[candidate_hash]
        st.session_state["processed_doc"] = cached["doc"]
        st.session_state["doc_hash"] = candidate_hash
        st.session_state["rag_pipeline"] = cached["pipeline"]
        st.session_state["doc_ready"] = True
        st.rerun()
        return

    st.session_state["upload_error"] = None
    try:
        with st.status("Preparing your document...", expanded=True) as status:
            progress = st.progress(0)

            st.write("Reading pages...")
            file_type, pages = extract_document_pages(staged["bytes"], staged["name"])
            progress.progress(35)

            st.write("Splitting into sections...")
            processed_doc = build_processed_document(
                raw_bytes=staged["bytes"],
                filename=staged["name"],
                file_type=file_type,
                pages=pages,
            )
            pipeline = DocuMindRAGPipeline(processed_doc)
            progress.progress(75)

            st.write("Building the book...")
            st.session_state["doc_cache"] = {
                candidate_hash: {"doc": processed_doc, "pipeline": pipeline}
            }
            st.session_state["processed_doc"] = processed_doc
            st.session_state["doc_hash"] = candidate_hash
            st.session_state["rag_pipeline"] = pipeline
            st.session_state["doc_ready"] = True
            st.session_state["book"] = {
                "current_page": 1,
                "from_page": 1,
                "target_pages": [1],
                "active_source": None,
                "flip_id": 1,
                "rendered_flip_id": -1,
                "mode": "open",
                "status_label": f"Opened {processed_doc.page_count} pages",
            }
            progress.progress(100)
            status.update(label="Document ready!", state="complete", expanded=False)

        st.rerun()
    except DocumentProcessingError as exc:
        reset_document_state(clear_staged=True)
        st.session_state["upload_error"] = str(exc)
        st.rerun()
    except Exception as exc:
        reset_document_state(clear_staged=True)
        st.session_state["upload_error"] = (
            f"Unexpected error while processing '{staged['name']}': {exc}"
        )
        st.rerun()


def remove_active_document() -> None:
    """Clear staged and processed document state and return to the empty upload state."""
    reset_document_state(clear_staged=True)
    st.session_state["empty_uploader_had_file"] = False
    st.session_state["last_attempted_hash"] = None
    st.session_state["upload_error"] = None
    st.rerun()


def main() -> None:
    """Application entry point."""
    init_session_state()
    inject_theme(st.session_state["theme"])
    st.markdown(
        f"<style>{widget_overrides_css(st.session_state['theme'])}</style>",
        unsafe_allow_html=True,
    )

    doc_ready: bool = bool(st.session_state.get("doc_ready"))
    doc: ProcessedDocument | None = st.session_state.get("processed_doc") if doc_ready else None
    pipeline: DocuMindRAGPipeline | None = st.session_state.get("rag_pipeline") if doc_ready else None

    render_top_bar(
        doc=doc,
        on_file_upload=handle_uploaded_file,
        on_remove_doc=remove_active_document,
    )

    if not doc_ready or doc is None or pipeline is None:
        render_empty_state(
            on_file_upload=handle_uploaded_file,
            on_generate_book=generate_staged_document,
            on_remove_doc=remove_active_document,
        )
    else:
        render_workspace(doc=doc, pipeline=pipeline, doc_ready=doc_ready)


if __name__ == "__main__":
    main()
