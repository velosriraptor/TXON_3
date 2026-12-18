"""
Layout components for DocuMind AI's split-pane workspace.

Provides:
- Slim single-row top bar (branding, file chip + Replace popover, monospace status strip,
  API status dot, Dark/Light theme toggle, and Settings popover)
- Centered empty-state hero with dashed drop zone and disabled suggestion chips
- Split-pane workspace with 3D Document Book on the left and AI Assistant tabs on the right
"""

from __future__ import annotations

import html
import re
from typing import Any, Callable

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

SUGGESTION_CHIPS = [
    "Summarize this document",
    "List the key takeaways",
    "What are the deadlines?",
]


def _svg_logo() -> str:
    return (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/>'
        '<path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>'
        "</svg>"
    )


def _svg_bot() -> str:
    return (
        '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 3l1.9 4.5L18.5 9l-4.6 1.5L12 15l-1.9-4.5L5.5 9l4.6-1.5L12 3z"/>'
        '<path d="M5 19l1-2.5L8.5 15 6 14l-1-2.5L4 14l-2.5 1L4 16.5z"/>'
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
1. Drop a `.pdf` or `.txt` document to open it in the interactive book.
2. Ask grounded questions in **Chat**; the book flips to cited pages and highlights exact passages.
3. Click any citation pill `[1]` or source card to jump directly to that passage.
4. Open **Summary** or **Key takeaways** to generate and cache document insights.
                """
            )
            if doc is not None and st.button("Clear chat history", key="settings_clear_chat", use_container_width=True):
                st.session_state["chat_history"] = []
                st.rerun()


def render_empty_state(
    on_file_upload: Callable[..., None],
    on_generate_book: Callable[[], None],
    on_remove_doc: Callable[[], None] | None = None,
) -> None:
    """Render the centered hero, dashed uploader drop zone, compact ready card, and disabled chips."""
    st.markdown(
        """
        <div class="dm-empty-hero">
            <h1 class="dm-empty-title">
                Ask your notes.
                <span class="dm-empty-accent">Get answers with proof.</span>
            </h1>
            <p class="dm-empty-sub">
                Upload a PDF or TXT document to flip through pages, ask strictly grounded questions,
                and verify every answer directly on the page.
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

        st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)
        chip_cols = st.columns(3, gap="small")
        for idx, chip_text in enumerate(SUGGESTION_CHIPS):
            with chip_cols[idx]:
                st.button(
                    chip_text,
                    key=f"empty_chip_{idx}",
                    disabled=True,
                    use_container_width=True,
                )


def _jump_to_source(source_key: str, page_number: int) -> None:
    """Callback that jumps the 3D book to a clicked citation's page and highlights it."""
    book = st.session_state["book"]
    prev_page = book.get("current_page", 1)
    book["from_page"] = prev_page
    book["target_pages"] = [page_number]
    book["current_page"] = page_number
    book["active_source"] = source_key
    book["mode"] = "jump"
    book["status_label"] = f"Jumping to Page {page_number}"
    book["flip_id"] = book.get("flip_id", 0) + 1


def _build_book_highlights(doc: ProcessedDocument) -> dict[int, list[dict[str, Any]]]:
    """Build per-page highlight spans from the latest assistant sources and active citation."""
    highlights: dict[int, list[dict[str, Any]]] = {}
    book = st.session_state.get("book", {})
    active_source_key = book.get("active_source")

    # Collect sources from the most recent assistant message with citations (or active message).
    active_sources: list[dict[str, Any]] = []
    for msg in reversed(st.session_state.get("chat_history", [])):
        if msg.get("role") == "assistant" and msg.get("sources"):
            active_sources = msg["sources"]
            break

    # If user clicked a citation from an earlier message, prefer that message's sources.
    if active_source_key:
        for msg in st.session_state.get("chat_history", []):
            for src in msg.get("sources", []):
                if src.get("source_key") == active_source_key:
                    active_sources = msg["sources"]
                    break

    for idx, src in enumerate(active_sources, start=1):
        page_num = src.get("page_number") or 1
        if page_num < 1 or page_num > len(doc.pages):
            continue
        is_active = src.get("source_key") == active_source_key or (
            active_source_key is None and idx == 1
        )
        highlights.setdefault(page_num, []).append(
            {
                "start_char": src.get("start_char", -1),
                "end_char": src.get("end_char", -1),
                "snippet": src.get("text", ""),
                "active": is_active,
                "citation_num": idx,
            }
        )
    return highlights


def _format_safe_markdown_html(text: str) -> str:
    """Escape HTML and format simple bold/italic/code spans cleanly for card rendering."""
    escaped = html.escape(text)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    return escaped.replace("\n", "<br>")


def _format_assistant_answer_html(answer_text: str, sources: list[dict[str, Any]], active_key: str | None) -> str:
    """Format assistant text cleanly and append inline citation pills [1][2] when sources exist."""
    formatted = _format_safe_markdown_html(answer_text)
    if not sources:
        return formatted

    pills = []
    for idx, src in enumerate(sources, start=1):
        is_active = src.get("source_key") == active_key or (active_key is None and idx == 1)
        cls = "dm-cite-pill dm-cite-pill-active" if is_active else "dm-cite-pill"
        pills.append(f'<span class="{cls}">[{idx}]</span>')
    return f"{formatted} {' '.join(pills)}"


def _submit_chat_question(
    question: str,
    pipeline: DocuMindRAGPipeline,
) -> None:
    """Run grounded Q&A, store citations, and trigger AI page traversal on the book."""
    history = st.session_state["chat_history"]
    prior_history = list(history)
    history.append({"role": "user", "content": question})

    qa_result = pipeline.answer_question(question, chat_history=prior_history)
    msg_index = len(history)

    serialized_sources: list[dict[str, Any]] = []
    if qa_result.has_answer and qa_result.sources:
        for idx, passage in enumerate(qa_result.sources, start=1):
            chunk = passage.chunk
            page_num = chunk.page_number or 1
            serialized_sources.append(
                {
                    "source_key": f"m{msg_index}_s{idx}",
                    "citation_num": idx,
                    "chunk_id": chunk.chunk_id,
                    "page_number": page_num,
                    "paragraph_index": chunk.paragraph_index,
                    "start_char": chunk.start_char,
                    "end_char": chunk.end_char,
                    "score": passage.score,
                    "text": chunk.text,
                }
            )

    history.append(
        {
            "role": "assistant",
            "content": qa_result.answer,
            "sources": serialized_sources,
        }
    )

    book = st.session_state["book"]
    if qa_result.has_answer and serialized_sources:
        cited_pages = [s["page_number"] for s in serialized_sources]
        rest_page = cited_pages[0]
        book["from_page"] = book.get("current_page", 1)
        book["target_pages"] = cited_pages
        book["current_page"] = rest_page
        book["active_source"] = serialized_sources[0]["source_key"]
        book["mode"] = "traverse"
        book["status_label"] = "Traversing cited pages..."
        book["flip_id"] = book.get("flip_id", 0) + 1
    else:
        # Insufficient info / nothing relevant: do not flip the book.
        book["target_pages"] = []
        book["mode"] = "idle"
        book["status_label"] = "No matching passage found"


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
    """Render the split-pane workspace: Document Book on left, AI Assistant on right."""
    if st.session_state.get("upload_error"):
        st.error(st.session_state["upload_error"])

    left_col, right_col = st.columns([1.15, 1], gap="medium")

    book = st.session_state["book"]
    pending_prompt = st.session_state.get("pending_chat_question")
    pending_insight = st.session_state.get("pending_insight")

    # Determine book animation state for this render pass.
    should_animate = book.get("flip_id", 0) != book.get("rendered_flip_id", -1)
    render_mode = book.get("mode", "idle") if should_animate else "idle"
    from_page = book.get("from_page", book.get("current_page", 1))
    target_pages = book.get("target_pages", []) if should_animate else []
    rest_page = book.get("current_page", 1)
    flip_id = book.get("flip_id", 0)
    status_label = book.get("status_label", "Ready")

    with left_col:
        highlights = _build_book_highlights(doc)
        render_book_component(
            pages=doc.pages,
            filename=doc.filename,
            file_type=doc.file_type,
            doc_hash=doc.file_hash,
            highlights=highlights,
            theme=st.session_state.get("theme", "dark"),
            from_page=from_page,
            target_pages=target_pages,
            rest_page=rest_page,
            flip_id=flip_id,
            mode=render_mode,
            status_label=status_label,
            height=760,
        )
        # Mark this flip_id as dispatched so unrelated reruns never replay it.
        if should_animate:
            book["rendered_flip_id"] = flip_id
            book["from_page"] = rest_page
            book["mode"] = "idle"

    with right_col:
        with st.container(border=True):
            tab_chat, tab_summary, tab_takeaways = st.tabs(
                ["Chat", "Summary", "Key takeaways"]
            )

            with tab_chat:
                chat_scroll = st.container(height=470, border=False)
                with chat_scroll:
                    if not st.session_state["chat_history"] and not pending_prompt:
                        st.markdown(
                            """
                            <div class="dm-assistant-bubble" style="max-width: 100%;">
                                Ask a question below or pick a suggestion chip.
                                Every answer cites exact pages and highlights them in the book.
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )

                    active_source_key = book.get("active_source")
                    for msg_idx, msg in enumerate(st.session_state["chat_history"]):
                        if msg["role"] == "user":
                            safe_user = html.escape(msg["content"]).replace("\n", "<br>")
                            st.markdown(
                                f'<div class="dm-msg-row dm-msg-row-user"><div class="dm-user-bubble">{safe_user}</div></div>',
                                unsafe_allow_html=True,
                            )
                        else:
                            sources = msg.get("sources", [])
                            body_html = _format_assistant_answer_html(
                                msg["content"], sources, active_source_key
                            )
                            st.markdown(
                                f"""
                                <div class="dm-msg-row dm-msg-row-assistant">
                                    <span class="dm-avatar">{_svg_bot()}</span>
                                    <div class="dm-assistant-bubble">{body_html}</div>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )

                            if sources:
                                st.markdown(
                                    '<div class="dm-sources-label">SOURCES FROM YOUR DOCUMENT</div>',
                                    unsafe_allow_html=True,
                                )
                                pill_cols = st.columns(min(len(sources), 4))
                                for s_idx, src in enumerate(sources):
                                    s_key = src["source_key"]
                                    is_active = s_key == active_source_key or (
                                        active_source_key is None and s_idx == 0
                                    )
                                    card_cls = (
                                        "dm-source-card dm-source-card-active"
                                        if is_active
                                        else "dm-source-card"
                                    )
                                    snippet = html.escape(src["text"][:180])
                                    if len(src["text"]) > 180:
                                        snippet += "..."

                                    with pill_cols[s_idx % len(pill_cols)]:
                                        st.button(
                                            f"[{src['citation_num']}] Page {src['page_number']}",
                                            key=f"pill_{msg_idx}_{s_key}",
                                            type="primary" if is_active else "secondary",
                                            use_container_width=True,
                                            on_click=_jump_to_source,
                                            args=(s_key, src["page_number"]),
                                        )

                                    st.markdown(
                                        f"""
                                        <div class="{card_cls}">
                                            <div class="dm-source-meta">
                                                [{src['citation_num']}] Page {src['page_number']} · paragraph {src['paragraph_index']}
                                            </div>
                                            <div class="dm-source-snippet">{snippet}</div>
                                        </div>
                                        """,
                                        unsafe_allow_html=True,
                                    )

                    if pending_prompt:
                        safe_pending = html.escape(pending_prompt).replace("\n", "<br>")
                        st.markdown(
                            f'<div class="dm-msg-row dm-msg-row-user"><div class="dm-user-bubble">{safe_pending}</div></div>',
                            unsafe_allow_html=True,
                        )
                        render_shimmer("Searching document and verifying citations...")

                # Suggestion chips above pinned chat input
                chip_cols = st.columns(3, gap="small")
                for idx, chip_text in enumerate(SUGGESTION_CHIPS):
                    with chip_cols[idx]:
                        if st.button(
                            chip_text,
                            key=f"active_chip_{idx}",
                            disabled=not doc_ready,
                            use_container_width=True,
                        ):
                            st.session_state["pending_chat_question"] = chip_text
                            st.rerun()

                user_input = st.chat_input(
                    f"Ask a question about {doc.filename}...",
                    key="workspace_chat_input",
                    disabled=not doc_ready,
                )
                st.markdown(
                    '<div class="dm-helper-line">Answers use only your uploaded document.</div>',
                    unsafe_allow_html=True,
                )

                if user_input:
                    st.session_state["pending_chat_question"] = user_input
                    st.rerun()

                if pending_prompt:
                    st.session_state["pending_chat_question"] = None
                    try:
                        _submit_chat_question(pending_prompt, pipeline)
                        st.rerun()
                    except (APIKeyConfigError, GeminiServiceError) as exc:
                        if (
                            st.session_state["chat_history"]
                            and st.session_state["chat_history"][-1]["role"] == "user"
                        ):
                            st.session_state["chat_history"].pop()
                        st.error(str(exc))
                    except Exception as exc:
                        if (
                            st.session_state["chat_history"]
                            and st.session_state["chat_history"][-1]["role"] == "user"
                        ):
                            st.session_state["chat_history"].pop()
                        st.error(f"Unexpected error: {exc}")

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
                    btn_label = "Regenerate" if summary_text else "Generate Summary"
                    if st.button(
                        btn_label,
                        key="summary_action_btn",
                        type="primary",
                        disabled=not doc_ready,
                        use_container_width=True,
                    ):
                        st.session_state["pending_insight"] = "summary"
                        book["from_page"] = book.get("current_page", 1)
                        book["current_page"] = 1
                        book["mode"] = "skim"
                        book["status_label"] = "Reading document..."
                        book["flip_id"] = book.get("flip_id", 0) + 1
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
                    t_label = "Regenerate" if takeaways_text else "Key Takeaways"
                    if st.button(
                        t_label,
                        key="takeaways_action_btn",
                        type="primary",
                        disabled=not doc_ready,
                        use_container_width=True,
                    ):
                        st.session_state["pending_insight"] = "takeaways"
                        book["from_page"] = book.get("current_page", 1)
                        book["current_page"] = 1
                        book["mode"] = "skim"
                        book["status_label"] = "Reading document..."
                        book["flip_id"] = book.get("flip_id", 0) + 1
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
