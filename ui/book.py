"""
Self-contained 3D Open-Book HTML/CSS/JS component for DocuMind AI.

Renders inside `streamlit.components.v1.html` with vanilla CSS 3D transforms,
virtualized spread rendering, theme token injection, cover-opening animation,
sequential AI page-traversal flips, and character-offset passage highlighting.
"""

from __future__ import annotations

import json
from typing import Any

import streamlit.components.v1 as components

from document_processor import BookPage
from ui.theme import GOOGLE_FONTS_URL, get_theme_tokens


def _serialize_pages(pages: list[BookPage]) -> list[dict[str, Any]]:
    """Convert BookPage objects into JSON-serializable payloads for the book iframe."""
    return [
        {
            "page_number": p.page_number,
            "text": p.text,
            "label": p.label,
            "is_empty": p.is_empty,
        }
        for p in pages
    ]


def build_book_html(
    pages: list[BookPage],
    filename: str,
    file_type: str,
    doc_hash: str,
    highlights: dict[int, list[dict[str, Any]]],
    theme: str,
    from_page: int,
    target_pages: list[int],
    rest_page: int,
    flip_id: int,
    mode: str = "idle",
    status_label: str = "",
) -> str:
    """Build the complete self-contained HTML/CSS/JS string for the 3D book component."""
    tokens = get_theme_tokens(theme)
    css_vars = "\n".join(f"  --dm-{k}: {v};" for k, v in tokens.items())

    payload = {
        "filename": filename,
        "fileType": file_type.upper(),
        "docHash": doc_hash,
        "pages": _serialize_pages(pages),
        "highlights": {str(k): v for k, v in highlights.items()},
        "fromPage": max(1, from_page),
        "targetPages": [max(1, p) for p in target_pages],
        "restPage": max(1, rest_page),
        "flipId": flip_id,
        "mode": mode,
        "statusLabel": status_label,
    }
    # Escape closing script tags safely when embedding JSON inside <script>.
    payload_json = json.dumps(payload).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="{GOOGLE_FONTS_URL}" rel="stylesheet">
<style>
:root {{
{css_vars}
}}

* {{
  box-sizing: border-box;
}}

html, body {{
  margin: 0;
  padding: 0;
  width: 100%;
  height: 100%;
  background: transparent;
  color: var(--dm-text);
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
  overflow: hidden;
}}

.book-shell {{
  display: flex;
  flex-direction: column;
  height: 748px;
  width: 100%;
  background: var(--dm-surface);
  border: 1px solid var(--dm-border);
  border-radius: 16px;
  padding: 14px 16px 12px 16px;
}}

.book-toolbar {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--dm-border);
  margin-bottom: 12px;
  flex-shrink: 0;
}}

.book-title-wrap {{
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}}

.book-badge {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  font-weight: 600;
  color: var(--dm-accent);
  background: var(--dm-accent-soft);
  border: 1px solid var(--dm-accent-border);
  padding: 3px 8px;
  border-radius: 999px;
  flex-shrink: 0;
}}

.book-status-pill {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  color: var(--dm-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}}

.book-status-pill.active {{
  color: var(--dm-accent);
  font-weight: 600;
}}

.book-nav {{
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}}

.nav-btn {{
  width: 34px;
  height: 32px;
  border-radius: 9px;
  border: 1px solid var(--dm-border);
  background: var(--dm-surface-2);
  color: var(--dm-text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: border-color 0.15s ease, color 0.15s ease, opacity 0.15s ease;
}}

.nav-btn:hover:not(:disabled) {{
  border-color: var(--dm-accent);
  color: var(--dm-accent);
}}

.nav-btn:disabled {{
  opacity: 0.4;
  cursor: not-allowed;
}}

.page-counter {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  color: var(--dm-muted);
  min-width: 96px;
  text-align: center;
}}

/* 3D Stage */
.stage-wrap {{
  position: relative;
  flex: 1;
  min-height: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  perspective: 2200px;
}}

.book-spread {{
  position: relative;
  width: 100%;
  height: 100%;
  display: grid;
  grid-template-columns: 1fr 1fr;
  background: var(--dm-paper-edge);
  border: 1px solid var(--dm-border);
  border-radius: 14px;
  box-shadow: 0 18px 40px var(--dm-spine-shadow);
  transform-style: preserve-3d;
  overflow: hidden;
  transition: opacity 0.2s ease;
}}

.book-spread.single-mode {{
  grid-template-columns: 1fr;
}}

/* Center Spine */
.spine-seam {{
  position: absolute;
  top: 0;
  bottom: 0;
  left: 50%;
  width: 26px;
  transform: translateX(-50%);
  pointer-events: none;
  z-index: 6;
  background: linear-gradient(
    90deg,
    transparent 0%,
    var(--dm-spine-shadow) 48%,
    var(--dm-border) 50%,
    var(--dm-spine-shadow) 52%,
    transparent 100%
  );
}}

.book-spread.single-mode .spine-seam {{
  display: none;
}}

/* Page leaves */
.page-leaf {{
  position: relative;
  height: 100%;
  background: var(--dm-paper);
  color: var(--dm-paper-text);
  display: flex;
  flex-direction: column;
  padding: 24px 26px 18px 26px;
  overflow: hidden;
}}

.page-leaf.left {{
  border-right: 1px solid var(--dm-border);
}}

.page-leaf.blank-end {{
  background: var(--dm-paper-edge);
  align-items: center;
  justify-content: center;
}}

.page-header {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  color: var(--dm-muted);
  margin-bottom: 14px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--dm-border);
  flex-shrink: 0;
}}

.page-cite-tag {{
  color: var(--dm-accent);
  background: var(--dm-accent-soft);
  border: 1px solid var(--dm-accent-border);
  padding: 1px 7px;
  border-radius: 999px;
  font-weight: 600;
  font-size: 10.5px;
}}

.page-scroll {{
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding-right: 6px;
  font-family: 'Source Serif 4', Georgia, serif;
  font-size: 15px;
  line-height: 1.72;
  color: var(--dm-paper-text);
}}

.page-scroll::-webkit-scrollbar {{
  width: 6px;
}}
.page-scroll::-webkit-scrollbar-thumb {{
  background: var(--dm-border);
  border-radius: 999px;
}}

.page-scroll p {{
  margin: 0 0 13px 0;
  white-space: pre-wrap;
  word-break: break-word;
}}

.page-empty {{
  font-family: 'Inter', sans-serif;
  font-style: italic;
  color: var(--dm-muted);
  font-size: 13.5px;
  padding-top: 32px;
  text-align: center;
}}

.page-footer {{
  margin-top: 10px;
  padding-top: 6px;
  border-top: 1px solid var(--dm-border);
  display: flex;
  justify-content: space-between;
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  color: var(--dm-muted);
  flex-shrink: 0;
}}

/* AI Citation Highlighting */
mark.dm-hl {{
  background: var(--dm-highlight-bg);
  color: var(--dm-paper-text);
  border-bottom: 2px solid var(--dm-accent);
  border-radius: 3px;
  padding: 1px 2px;
}}

mark.dm-hl.is-active {{
  box-shadow: 0 0 0 2px var(--dm-accent-soft);
}}

/* 3D Cover Opening Overlay */
.cover-overlay {{
  position: absolute;
  inset: 0;
  z-index: 20;
  perspective: 2200px;
  pointer-events: none;
  display: none;
}}

.cover-overlay.visible {{
  display: block;
}}

.cover-door {{
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  width: 50%;
  transform-origin: left center;
  transform-style: preserve-3d;
  background: var(--dm-cover-bg);
  border: 1px solid var(--dm-border);
  border-left: 10px solid var(--dm-accent);
  border-radius: 4px 14px 14px 4px;
  box-shadow: 0 22px 45px var(--dm-spine-shadow);
  padding: 36px 28px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  backface-visibility: hidden;
}}

.cover-door.opening {{
  animation: coverOpen 900ms cubic-bezier(0.4, 0.0, 0.2, 1) forwards;
}}

.cover-kicker {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--dm-accent);
}}

.cover-title {{
  font-family: 'Space Grotesk', sans-serif;
  font-size: 22px;
  font-weight: 700;
  line-height: 1.28;
  color: var(--dm-cover-text);
  word-break: break-word;
  margin-top: 10px;
}}

.cover-meta {{
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  color: var(--dm-muted);
}}

@keyframes coverOpen {{
  0% {{
    transform: rotateY(0deg);
    opacity: 1;
  }}
  85% {{
    opacity: 1;
  }}
  100% {{
    transform: rotateY(-172deg);
    opacity: 0;
  }}
}}

/* 3D Page Flipping Leaf */
.flip-leaf {{
  position: absolute;
  top: 0;
  bottom: 0;
  width: 50%;
  z-index: 15;
  pointer-events: none;
  transform-style: preserve-3d;
  display: none;
}}

.flip-leaf.active {{
  display: block;
}}

.flip-leaf.forward {{
  right: 0;
  transform-origin: left center;
}}

.flip-leaf.backward {{
  left: 0;
  transform-origin: right center;
}}

.flip-face {{
  position: absolute;
  inset: 0;
  backface-visibility: hidden;
  background: var(--dm-paper);
  border: 1px solid var(--dm-border);
  overflow: hidden;
}}

.flip-face.back {{
  transform: rotateY(180deg);
}}

.flip-curl {{
  position: absolute;
  inset: 0;
  pointer-events: none;
  background: linear-gradient(
    90deg,
    var(--dm-curl-shadow) 0%,
    transparent 24%,
    transparent 78%,
    var(--dm-curl-shadow) 100%
  );
}}

.flip-leaf.forward.animating {{
  animation: flipForward var(--flip-duration, 700ms) cubic-bezier(0.45, 0.05, 0.25, 1) forwards;
}}

.flip-leaf.backward.animating {{
  animation: flipBackward var(--flip-duration, 700ms) cubic-bezier(0.45, 0.05, 0.25, 1) forwards;
}}

@keyframes flipForward {{
  0% {{
    transform: rotateY(0deg);
    box-shadow: -8px 0 24px var(--dm-spine-shadow);
  }}
  50% {{
    box-shadow: -22px 0 38px var(--dm-spine-shadow);
  }}
  100% {{
    transform: rotateY(-180deg);
    box-shadow: 0 0 8px transparent;
  }}
}}

@keyframes flipBackward {{
  0% {{
    transform: rotateY(0deg);
    box-shadow: 8px 0 24px var(--dm-spine-shadow);
  }}
  50% {{
    box-shadow: 22px 0 38px var(--dm-spine-shadow);
  }}
  100% {{
    transform: rotateY(180deg);
    box-shadow: 0 0 8px transparent;
  }}
}}

@media (max-width: 700px) {{
  .book-shell {{
    height: 620px;
    padding: 10px 10px 10px 10px;
  }}
  .page-leaf {{
    padding: 16px 16px 12px 16px;
  }}
  .cover-door {{
    width: 100%;
  }}
  .flip-leaf {{
    width: 100%;
  }}
}}

@media (prefers-reduced-motion: reduce) {{
  .cover-door.opening,
  .flip-leaf.forward.animating,
  .flip-leaf.backward.animating {{
    animation: none !important;
  }}
}}
</style>
</head>
<body>
<div class="book-shell" id="bookShell">
  <div class="book-toolbar">
    <div class="book-title-wrap">
      <span class="book-badge" id="fileBadge">DOC</span>
      <span class="book-status-pill" id="statusPill">Ready</span>
    </div>
    <div class="book-nav">
      <button class="nav-btn" id="prevBtn" type="button" aria-label="Previous page">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="15 18 9 12 15 6"></polyline></svg>
      </button>
      <span class="page-counter" id="pageCounter">Page 1 / 1</span>
      <button class="nav-btn" id="nextBtn" type="button" aria-label="Next page">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"></polyline></svg>
      </button>
    </div>
  </div>

  <div class="stage-wrap" id="stageWrap">
    <div class="book-spread" id="bookSpread"></div>
    <div class="flip-leaf" id="flipLeaf">
      <div class="flip-face front"><div class="flip-curl"></div></div>
      <div class="flip-face back"><div class="flip-curl"></div></div>
    </div>
    <div class="cover-overlay" id="coverOverlay">
      <div class="cover-door" id="coverDoor">
        <div>
          <div class="cover-kicker" id="coverKicker">DOCUMIND READER</div>
          <div class="cover-title" id="coverTitle"></div>
        </div>
        <div class="cover-meta" id="coverMeta"></div>
      </div>
    </div>
  </div>
</div>

<script>
(function() {{
  const DATA = {payload_json};
  const pages = DATA.pages || [];
  const totalPages = pages.length;
  const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  const spreadEl = document.getElementById('bookSpread');
  const flipLeafEl = document.getElementById('flipLeaf');
  const coverOverlayEl = document.getElementById('coverOverlay');
  const coverDoorEl = document.getElementById('coverDoor');
  const prevBtn = document.getElementById('prevBtn');
  const nextBtn = document.getElementById('nextBtn');
  const counterEl = document.getElementById('pageCounter');
  const statusPill = document.getElementById('statusPill');
  const fileBadge = document.getElementById('fileBadge');

  fileBadge.textContent = DATA.fileType || 'DOC';
  document.getElementById('coverTitle').textContent = DATA.filename || 'Document';
  document.getElementById('coverMeta').textContent = totalPages + (totalPages === 1 ? ' page' : ' pages');

  let singleMode = window.innerWidth <= 700;
  let currentSpread = 0;
  let isAnimating = false;

  const storageKey = 'dm_book_pos_' + DATA.docHash;
  const flipSeenKey = 'dm_book_flip_' + DATA.docHash;

  function spreadForPage(pageNum) {{
    const clamped = Math.max(1, Math.min(totalPages, pageNum || 1));
    return singleMode ? (clamped - 1) : Math.floor((clamped - 1) / 2);
  }}

  function maxSpreadIndex() {{
    if (totalPages <= 1) return 0;
    return singleMode ? (totalPages - 1) : Math.floor((totalPages - 1) / 2);
  }}

  function escapeHtml(str) {{
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }}

  function renderHighlightedText(pageObj) {{
    if (!pageObj || pageObj.is_empty || !pageObj.text) {{
      return '<div class="page-empty">No extractable text on this page</div>';
    }}
    const text = pageObj.text;
    const pageHighlights = (DATA.highlights && DATA.highlights[String(pageObj.page_number)]) || [];
    if (!pageHighlights.length) {{
      return formatParagraphs(escapeHtml(text));
    }}

    // Resolve non-overlapping character ranges within this page.
    const spans = [];
    for (const hl of pageHighlights) {{
      let s = typeof hl.start_char === 'number' ? hl.start_char : -1;
      let e = typeof hl.end_char === 'number' ? hl.end_char : -1;
      if (s < 0 || e <= s || e > text.length) {{
        const needle = (hl.snippet || '').trim().slice(0, 120);
        if (needle) {{
          const idx = text.toLowerCase().indexOf(needle.toLowerCase());
          if (idx !== -1) {{
            s = idx;
            e = idx + needle.length;
          }}
        }}
      }}
      if (s >= 0 && e > s && e <= text.length) {{
        spans.push({{ start: s, end: e, active: !!hl.active }});
      }}
    }}

    if (!spans.length) {{
      return formatParagraphs(escapeHtml(text));
    }}

    spans.sort((a, b) => a.start - b.start || (b.active ? 1 : 0) - (a.active ? 1 : 0));
    const merged = [];
    for (const sp of spans) {{
      const prev = merged[merged.length - 1];
      if (prev && sp.start < prev.end) {{
        prev.end = Math.max(prev.end, sp.end);
        prev.active = prev.active || sp.active;
      }} else {{
        merged.push({{ ...sp }});
      }}
    }}

    let html = '';
    let cursor = 0;
    for (const sp of merged) {{
      if (sp.start > cursor) {{
        html += escapeHtml(text.slice(cursor, sp.start));
      }}
      const cls = sp.active ? 'dm-hl is-active' : 'dm-hl';
      const attr = sp.active ? ' data-active-hl="true"' : '';
      html += '<mark class="' + cls + '"' + attr + '>' + escapeHtml(text.slice(sp.start, sp.end)) + '</mark>';
      cursor = sp.end;
    }}
    if (cursor < text.length) {{
      html += escapeHtml(text.slice(cursor));
    }}
    return formatParagraphs(html);
  }}

  function formatParagraphs(htmlText) {{
    const parts = htmlText.split(/\\n\\n+/);
    return parts.map(p => '<p>' + p.replace(/\\n/g, '<br>') + '</p>').join('');
  }}

  function buildPageHtml(pageIndex, sideClass) {{
    if (pageIndex < 0 || pageIndex >= totalPages) {{
      return '<div class="page-leaf blank-end ' + sideClass + '"><div class="page-empty">End of document</div></div>';
    }}
    const pageObj = pages[pageIndex];
    const pageHighlights = (DATA.highlights && DATA.highlights[String(pageObj.page_number)]) || [];
    const citeNums = pageHighlights
      .map(h => h.citation_num)
      .filter((v, i, arr) => v && arr.indexOf(v) === i);
    const citeBadge = citeNums.length
      ? '<span class="page-cite-tag">' + citeNums.map(n => '[' + n + ']').join(' ') + '</span>'
      : '';

    return (
      '<article class="page-leaf ' + sideClass + '" data-page="' + pageObj.page_number + '">' +
        '<div class="page-header">' +
          '<span>' + escapeHtml(DATA.filename) + '</span>' +
          citeBadge +
        '</div>' +
        '<div class="page-scroll">' + renderHighlightedText(pageObj) + '</div>' +
        '<div class="page-footer">' +
          '<span>Page ' + pageObj.page_number + '</span>' +
          '<span>' + totalPages + ' total</span>' +
        '</div>' +
      '</article>'
    );
  }}

  // Virtualized rendering: only build DOM for the visible spread (1 or 2 pages),
  // pre-warm nearby spread metadata lazily, and scroll active highlight into view.
  function renderSpread(spreadIdx) {{
    currentSpread = Math.max(0, Math.min(maxSpreadIndex(), spreadIdx));
    spreadEl.classList.toggle('single-mode', singleMode);

    if (singleMode) {{
      spreadEl.innerHTML = buildPageHtml(currentSpread, 'single');
      counterEl.textContent = 'Page ' + (currentSpread + 1) + ' / ' + totalPages;
    }} else {{
      const leftIdx = currentSpread * 2;
      const rightIdx = leftIdx + 1;
      spreadEl.innerHTML =
        buildPageHtml(leftIdx, 'left') +
        '<div class="spine-seam"></div>' +
        buildPageHtml(rightIdx, 'right');

      const leftNum = leftIdx + 1;
      const rightNum = rightIdx < totalPages ? (rightIdx + 1) : null;
      const label = rightNum ? ('Page ' + leftNum + '-' + rightNum + ' / ' + totalPages) : ('Page ' + leftNum + ' / ' + totalPages);
      counterEl.textContent = label;
    }}

    prevBtn.disabled = isAnimating || currentSpread <= 0;
    nextBtn.disabled = isAnimating || currentSpread >= maxSpreadIndex();

    try {{
      window.sessionStorage.setItem(storageKey, String(currentSpread));
    }} catch (e) {{}}

    requestAnimationFrame(() => {{
      const activeMark = spreadEl.querySelector('mark[data-active-hl="true"]') || spreadEl.querySelector('mark.dm-hl');
      if (activeMark) {{
        activeMark.scrollIntoView({{ behavior: reducedMotion ? 'auto' : 'smooth', block: 'center' }});
      }}
    }});
  }}

  function setStatus(text, isActive) {{
    statusPill.textContent = text || 'Ready';
    statusPill.classList.toggle('active', !!isActive);
  }}

  function animateFlipToSpread(targetSpread, durationMs, onDone) {{
    const clamped = Math.max(0, Math.min(maxSpreadIndex(), targetSpread));
    if (clamped === currentSpread) {{
      renderSpread(clamped);
      if (onDone) onDone();
      return;
    }}

    if (reducedMotion) {{
      spreadEl.style.opacity = '0.35';
      setTimeout(() => {{
        renderSpread(clamped);
        spreadEl.style.opacity = '1';
        if (onDone) onDone();
      }}, 140);
      return;
    }}

    const direction = clamped > currentSpread ? 'forward' : 'backward';
    flipLeafEl.style.setProperty('--flip-duration', durationMs + 'ms');
    flipLeafEl.className = 'flip-leaf active ' + direction + ' animating';

    setTimeout(() => {{
      renderSpread(clamped);
    }}, Math.floor(durationMs * 0.52));

    setTimeout(() => {{
      flipLeafEl.className = 'flip-leaf';
      if (onDone) onDone();
    }}, durationMs + 30);
  }}

  function runCoverOpening(done) {{
    if (reducedMotion) {{
      spreadEl.style.opacity = '0.2';
      renderSpread(0);
      setTimeout(() => {{
        spreadEl.style.opacity = '1';
        if (done) done();
      }}, 180);
      return;
    }}
    renderSpread(0);
    coverOverlayEl.classList.add('visible');
    coverDoorEl.classList.remove('opening');
    void coverDoorEl.offsetWidth;
    coverDoorEl.classList.add('opening');
    setStatus('Opening document...', true);
    setTimeout(() => {{
      coverOverlayEl.classList.remove('visible');
      setStatus(DATA.statusLabel || 'Ready', false);
      if (done) done();
    }}, 920);
  }}

  function runSequence(spreadQueue, stepPauseMs, flipDurationMs, finalSpread, finalLabel) {{
    isAnimating = true;
    prevBtn.disabled = true;
    nextBtn.disabled = true;

    let idx = 0;
    function step() {{
      if (idx >= spreadQueue.length) {{
        if (finalSpread !== null && finalSpread !== currentSpread) {{
          animateFlipToSpread(finalSpread, flipDurationMs, () => {{
            isAnimating = false;
            renderSpread(finalSpread);
            setStatus(finalLabel || 'Ready', false);
          }});
        }} else {{
          isAnimating = false;
          renderSpread(currentSpread);
          setStatus(finalLabel || 'Ready', false);
        }}
        return;
      }}
      const nextSpread = spreadQueue[idx++];
      animateFlipToSpread(nextSpread, flipDurationMs, () => {{
        setTimeout(step, stepPauseMs);
      }});
    }}
    step();
  }}

  // Navigation buttons & keyboard arrows
  prevBtn.addEventListener('click', () => {{
    if (isAnimating || currentSpread <= 0) return;
    isAnimating = true;
    animateFlipToSpread(currentSpread - 1, 700, () => {{
      isAnimating = false;
      renderSpread(currentSpread);
    }});
  }});

  nextBtn.addEventListener('click', () => {{
    if (isAnimating || currentSpread >= maxSpreadIndex()) return;
    isAnimating = true;
    animateFlipToSpread(currentSpread + 1, 700, () => {{
      isAnimating = false;
      renderSpread(currentSpread);
    }});
  }});

  window.addEventListener('keydown', (evt) => {{
    if (evt.key === 'ArrowLeft') prevBtn.click();
    if (evt.key === 'ArrowRight') nextBtn.click();
  }});

  window.addEventListener('resize', () => {{
    const nextSingle = window.innerWidth <= 700;
    if (nextSingle !== singleMode) {{
      const activePage = singleMode ? (currentSpread + 1) : (currentSpread * 2 + 1);
      singleMode = nextSingle;
      renderSpread(spreadForPage(activePage));
    }}
  }});

  // Determine initial rendering and whether a flip sequence should play.
  let lastSeenFlip = -1;
  try {{
    const rawFlip = window.sessionStorage.getItem(flipSeenKey);
    if (rawFlip !== null) lastSeenFlip = parseInt(rawFlip, 10);
  }} catch (e) {{}}

  const isNewFlip = DATA.flipId > 0 && DATA.flipId !== lastSeenFlip;
  if (isNewFlip) {{
    try {{
      window.sessionStorage.setItem(flipSeenKey, String(DATA.flipId));
    }} catch (e) {{}}
  }}

  if (DATA.mode === 'open' && isNewFlip) {{
    setStatus('Opening document...', true);
    runCoverOpening();
  }} else if (DATA.mode === 'traverse' && isNewFlip && DATA.targetPages.length) {{
    renderSpread(spreadForPage(DATA.fromPage));
    const uniqueSpreads = [];
    for (const p of DATA.targetPages) {{
      const sp = spreadForPage(p);
      if (uniqueSpreads[uniqueSpreads.length - 1] !== sp) uniqueSpreads.push(sp);
    }}
    const restSp = spreadForPage(DATA.restPage || DATA.targetPages[0]);
    setStatus(DATA.statusLabel || 'Reading cited pages...', true);
    runSequence(uniqueSpreads, 900, 700, restSp, 'Cited page ' + (DATA.restPage || DATA.targetPages[0]));
  }} else if (DATA.mode === 'jump' && isNewFlip && DATA.targetPages.length) {{
    renderSpread(spreadForPage(DATA.fromPage));
    const destSpread = spreadForPage(DATA.targetPages[0]);
    setStatus(DATA.statusLabel || ('Jumping to Page ' + DATA.targetPages[0]), true);
    runSequence([destSpread], 100, 700, destSpread, 'Page ' + DATA.targetPages[0]);
  }} else if (DATA.mode === 'skim' && isNewFlip) {{
    renderSpread(0);
    const totalSp = maxSpreadIndex();
    const skimQueue = [];
    const stepSize = Math.max(1, Math.ceil((totalSp + 1) / 5));
    for (let s = 1; s <= totalSp; s += stepSize) {{
      skimQueue.push(s);
    }}
    if (!skimQueue.length && totalSp > 0) skimQueue.push(totalSp);
    setStatus(DATA.statusLabel || 'Reading document...', true);
    runSequence(skimQueue, 120, 250, 0, 'Summary ready');
  }} else {{
    // Unrelated rerun (theme toggle, tab change): preserve user's resting spread.
    let initialSpread = spreadForPage(DATA.restPage || DATA.fromPage);
    try {{
      const saved = window.sessionStorage.getItem(storageKey);
      if (saved !== null && DATA.mode === 'idle') {{
        initialSpread = parseInt(saved, 10);
      }}
    }} catch (e) {{}}
    renderSpread(initialSpread);
    setStatus(DATA.statusLabel || 'Ready', false);
  }}
}})();
</script>
</body>
</html>
"""


def render_book_component(
    pages: list[BookPage],
    filename: str,
    file_type: str,
    doc_hash: str,
    highlights: dict[int, list[dict[str, Any]]],
    theme: str,
    from_page: int,
    target_pages: list[int],
    rest_page: int,
    flip_id: int,
    mode: str = "idle",
    status_label: str = "",
    height: int = 760,
) -> None:
    """Render the self-contained 3D Document Book component in Streamlit."""
    book_html = build_book_html(
        pages=pages,
        filename=filename,
        file_type=file_type,
        doc_hash=doc_hash,
        highlights=highlights,
        theme=theme,
        from_page=from_page,
        target_pages=target_pages,
        rest_page=rest_page,
        flip_id=flip_id,
        mode=mode,
        status_label=status_label,
    )
    components.html(book_html, height=height, scrolling=False)
