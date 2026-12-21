"""
Layout components for DocuMind AI's split-pane workspace.

Provides:
- Slim single-row top bar (branding, file chip + Replace popover, monospace status strip,
  API status dot, Dark/Light theme toggle, and Settings popover)
- Centered empty-state hero with dashed drop zone and compact Generate book card
- Split-pane workspace with 3D Document Book on the left and Summary / Key takeaways tabs on the right
"""

from __future__ import annotations

import html
import re
from typing import Callable

import streamlit as st

from document_processor import ProcessedDocument
from rag_pipeline import (
    APIKeyConfigError,
    DocuMindRAGPipeline,
    GeminiServiceError,
    get_configured_model_name,
    is_api_key_configured,
)
from ui.book import render_book_component


def _svg_logo() -> str:
    return (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/>'
        '<path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>'
        "</svg>"
    )


def _svg_file() -> str:
    return (
        '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>'
        '<polyline points="14 2 14 8 20 8"/>'
        "</svg>"
    )


def render_shimmer(label: str) -> None:
    """Render an animated shimmer placeholder while Gemini generates a response."""
    safe_label = html.escape(label)
    st.markdown(
        f"""
        <div class="dm-shimmer-box" role="status" aria-live="polite">
            <div class="dm-shimmer-label">{safe_label}</div>
            <div class="dm-shimmer-line"></div>
            <div class="dm-shimmer-line"></div>
            <div class="dm-shimmer-line short"></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _format_file_size(num_bytes: int) -> str:
    """Format byte size into a compact human-readable string."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def render_top_bar(
    doc: ProcessedDocument | None,
    on_file_upload: Callable[..., None],
    on_remove_doc: Callable[[], None] | None = None,
) -> None:
    """Render the slim single-row top navigation and status bar."""
    key_ok, key_msg = is_api_key_configured()
    current_theme = st.session_state.get("theme", "dark")

    col_brand, col_file, col_status, col_api, col_theme, col_settings = st.columns(
        [1.5, 2.3, 2.1, 1.5, 0.9, 0.9],
        vertical_alignment="center",
    )

    with col_brand:
        st.markdown(
            f"""
            <div class="dm-brand">
                <span class="dm-brand-icon">{_svg_logo()}</span>
                <span>DocuMind</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_file:
        if doc is not None:
            safe_name = html.escape(doc.filename)
            f_col, r_col = st.columns([2.2, 1.1], vertical_alignment="center")
            with f_col:
                st.markdown(
                    f'<div class="dm-file-chip" title="{safe_name}">{_svg_file()}<span>{safe_name}</span></div>',
                    unsafe_allow_html=True,
                )
            with r_col:
                with st.popover("Replace", use_container_width=True):
                    st.caption("Upload a different PDF or TXT file")
                    replacement = st.file_uploader(
                        "Replace document",
                        type=["pdf", "txt"],
                        label_visibility="collapsed",
                        key="replace_document_uploader",
                    )
                    if replacement is not None:
                        on_file_upload(replacement, source="replace")
                    if on_remove_doc is not None and st.button(
                        "Remove document",
                        key="top_remove_doc_btn",
                        use_container_width=True,
                    ):
                        on_remove_doc()
        else:
            st.markdown(
                '<div class="dm-file-chip">No file loaded</div>',
                unsafe_allow_html=True,
            )

    with col_status:
        if doc is not None:
            status_text = f"{doc.page_count} pages · {len(doc.chunks)} chunks · Gemini"
        else:
            status_text = "0 pages · 0 chunks · Gemini"
        st.markdown(
            f'<div class="dm-status-strip">{html.escape(status_text)}</div>',
            unsafe_allow_html=True,
        )

    with col_api:
        dot_cls = "dm-dot-ok" if key_ok else "dm-dot-warn"
        api_label = "API key connected" if key_ok else "API key missing"
        st.markdown(
            f'<div class="dm-api-pill"><span class="dm-dot {dot_cls}"></span><span>{api_label}</span></div>',
            unsafe_allow_html=True,
        )

    with col_theme:
        toggle_label = "Light" if current_theme == "dark" else "Dark"
        if st.button(toggle_label, key="theme_toggle_btn", use_container_width=True):
            st.session_state["theme"] = "light" if current_theme == "dark" else "dark"
            st.rerun()

    with col_settings:
        with st.popover("Settings", use_container_width=True):
            st.markdown("#### Settings & Guide")
            st.caption(f"Model: `{get_configured_model_name()}`")
            if key_ok:
                st.success("Gemini API key connected from environment / secrets.")
            else:
                st.warning(key_msg)

            st.markdown("**How to use DocuMind**")
            st.markdown(
                """
1. Drop a `.pdf` or `.txt` document and click **Generate book** to open it in the interactive reader.
2. Flip through pages using the navigation buttons or arrow keys.
3. Open **Summary** or **Key takeaways** to generate and cache document insights.
                """
            )


def render_empty_state(
    on_file_upload: Callable[..., None],
    on_generate_book: Callable[[], None],
    on_remove_doc: Callable[[], None] | None = None,
) -> None:
    """Render the centered hero, dashed uploader drop zone, and compact ready card."""
    st.markdown(
        """
        <div class="dm-empty-hero">
            <h1 class="dm-empty-title">
                Read your notes.
                <span class="dm-empty-accent">Get instant insights.</span>
            </h1>
            <p class="dm-empty-sub">
                Upload a PDF or text file, read it as a book, and get a summary and key takeaways.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    _, center_col, _ = st.columns([1, 2.2, 1])
    with center_col:
        uploaded = st.file_uploader(
            "Drop your PDF or TXT file here",
            type=["pdf", "txt"],
            help="Limit 200MB per file • PDF or TXT",
            key="empty_state_uploader",
            label_visibility="collapsed",
        )
        if uploaded is not None:
            on_file_upload(uploaded, source="empty")
        else:
            on_file_upload(None, source="empty")

        staged = st.session_state.get("staged_file")
        if staged is not None:
            safe_name = html.escape(staged["name"])
            size_label = _format_file_size(int(staged["size"]))
            page_count = staged.get("page_count")
            meta_parts = [size_label]
            if page_count is not None:
                meta_parts.append(f"{page_count} {'page' if page_count == 1 else 'pages'}")
            meta_text = " · ".join(meta_parts)

            st.markdown(
                f"""
                <div class="dm-source-card" style="margin-top: 0.65rem; margin-bottom: 0.65rem;">
                    <div class="dm-source-meta">{_svg_file()} {safe_name}</div>
                    <div class="dm-source-snippet">{html.escape(meta_text)} · Ready to process</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button(
                "Generate book",
                type="primary",
                use_container_width=True,
                key="generate_book_btn",
            ):
                on_generate_book()

            if staged.get("source") == "replace" and on_remove_doc is not None:
                if st.button("Remove file", key="staged_remove_btn", use_container_width=True):
                    on_remove_doc()

        if st.session_state.get("upload_error"):
            st.error(st.session_state["upload_error"])


def _format_safe_markdown_html(text: str) -> str:
    """Escape HTML and format simple bold/code spans cleanly for card rendering."""
    escaped = html.escape(text)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    return escaped.replace("\n", "<br>")


def _parse_takeaways(markdown_text: str) -> list[str]:
    """Extract clean bullet items from generated key takeaways markdown."""
    items: list[str] = []
    for raw_line in markdown_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        cleaned = re.sub(r"^([-*•]|\d+[.)])\s+", "", line).strip()
        if cleaned:
            items.append(cleaned)
    return items if items else [markdown_text.strip()]


def render_workspace(
    doc: ProcessedDocument,
    pipeline: DocuMindRAGPipeline,
    doc_ready: bool = True,
) -> None:
    """Render the split-pane workspace: Document Book on left, Summary & Key takeaways on right."""
    if st.session_state.get("upload_error"):
        st.error(st.session_state["upload_error"])

    left_col, right_col = st.columns([1.15, 1], gap="medium")

    book = st.session_state["book"]
    pending_insight = st.session_state.get("pending_insight")

    render_mode = book.get("mode", "idle")
    current_page = book.get("current_page", 1)
    status_label = book.get("status_label", "Ready")

    with left_col:
        render_book_component(
            pages=doc.pages,
            filename=doc.filename,
            file_type=doc.file_type,
            doc_hash=doc.file_hash,
            theme=st.session_state.get("theme", "dark"),
            current_page=current_page,
            mode=render_mode,
            status_label=status_label,
            height=760,
        )
        # Clear transient opening/skimming animation mode so unrelated reruns never replay it.
        if render_mode != "idle":
            book["mode"] = "idle"

    with right_col:
        with st.container(border=True):
            tab_summary, tab_takeaways = st.tabs(["Summary", "Key takeaways"])

            with tab_summary:
                summary_text = st.session_state.get("summary_text")
                top_s1, top_s2 = st.columns([2, 1], vertical_alignment="center")
                with top_s1:
                    if summary_text:
                        st.markdown(
                            '<span class="dm-cache-badge">Generated once - cached</span>',
                            unsafe_allow_html=True,
                        )
                    else:
                        st.caption("Concise overview grounded strictly in your document.")
                with top_s2:
                    btn_label = "Regenerate" if summary_text else "Generate summary"
                    if st.button(
                        btn_label,
                        key="summary_action_btn",
                        type="primary",
                        disabled=not doc_ready,
                        use_container_width=True,
                    ):
                        st.session_state["pending_insight"] = "summary"
                        book["current_page"] = 1
                        book["mode"] = "skim"
                        book["status_label"] = "Reading document..."
                        st.rerun()

                if pending_insight == "summary":
                    render_shimmer("Reading document to generate summary...")
                    st.session_state["pending_insight"] = None
                    try:
                        st.session_state["summary_text"] = pipeline.generate_summary()
                        book["mode"] = "idle"
                        book["current_page"] = 1
                        book["status_label"] = "Summary ready"
                        st.rerun()
                    except (APIKeyConfigError, GeminiServiceError) as exc:
                        st.error(str(exc))
                elif summary_text:
                    st.markdown(
                        f'<div class="dm-insight-card">{_format_safe_markdown_html(summary_text)}</div>',
                        unsafe_allow_html=True,
                    )

            with tab_takeaways:
                takeaways_text = st.session_state.get("takeaways_text")
                top_t1, top_t2 = st.columns([2, 1], vertical_alignment="center")
                with top_t1:
                    if takeaways_text:
                        st.markdown(
                            '<span class="dm-cache-badge">Generated once - cached</span>',
                            unsafe_allow_html=True,
                        )
                    else:
                        st.caption("Most important points extracted from your document.")
                with top_t2:
                    t_label = "Regenerate" if takeaways_text else "Generate key takeaways"
                    if st.button(
                        t_label,
                        key="takeaways_action_btn",
                        type="primary",
                        disabled=not doc_ready,
                        use_container_width=True,
                    ):
                        st.session_state["pending_insight"] = "takeaways"
                        book["current_page"] = 1
                        book["mode"] = "skim"
                        book["status_label"] = "Reading document..."
                        st.rerun()

                if pending_insight == "takeaways":
                    render_shimmer("Reading document to extract key takeaways...")
                    st.session_state["pending_insight"] = None
                    try:
                        st.session_state["takeaways_text"] = pipeline.generate_key_takeaways()
                        book["mode"] = "idle"
                        book["current_page"] = 1
                        book["status_label"] = "Key takeaways ready"
                        st.rerun()
                    except (APIKeyConfigError, GeminiServiceError) as exc:
                        st.error(str(exc))
                elif takeaways_text:
                    items = _parse_takeaways(takeaways_text)
                    rendered_items = []
                    for idx, item in enumerate(items, start=1):
                        num_str = f"{idx:02d}"
                        rendered_items.append(
                            f'<div class="dm-takeaway-item">'
                            f'<span class="dm-takeaway-num">{num_str}</span>'
                            f'<div class="dm-takeaway-body">{_format_safe_markdown_html(item)}</div>'
                            f"</div>"
                        )
                    st.markdown("\n".join(rendered_items), unsafe_allow_html=True)
