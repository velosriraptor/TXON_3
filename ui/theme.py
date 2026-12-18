"""
Single-source theme tokens and global CSS injection for DocuMind AI.

All Dark and Light mode colors, typography, and component styles live here
as CSS custom properties—no hard-coded colors appear outside this module.
"""

from __future__ import annotations

import streamlit as st

GOOGLE_FONTS_URL = (
    "https://fonts.googleapis.com/css2?"
    "family=Inter:wght@400;500;600;700&"
    "family=JetBrains+Mono:wght@400;500;600&"
    "family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;1,8..60,400&"
    "family=Space+Grotesk:wght@500;600;700&display=swap"
)

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0A0C11",
        "surface": "#11141B",
        "surface-2": "#1B2030",
        "dropzone": "#0F1218",
        "dropzone-border": "#2A3042",
        "border": "#1E2330",
        "text": "#E8EAF0",
        "muted": "#9AA3B5",
        "accent": "#8E7CFF",
        "accent-hover": "#A192FF",
        "accent-soft": "rgba(142, 124, 255, 0.16)",
        "accent-border": "rgba(142, 124, 255, 0.45)",
        "on-accent": "#0A0C11",
        "success": "#4FD1C5",
        "success-soft": "rgba(79, 209, 197, 0.14)",
        "warning": "#F2B84B",
        "warning-soft": "rgba(242, 184, 75, 0.14)",
        "paper": "#151922",
        "paper-edge": "#10131B",
        "paper-text": "#D5D9E3",
        "spine-shadow": "rgba(0, 0, 0, 0.55)",
        "curl-shadow": "rgba(0, 0, 0, 0.38)",
        "cover-bg": "#181D2B",
        "cover-text": "#E8EAF0",
        "highlight-bg": "rgba(142, 124, 255, 0.16)",
        "shimmer-base": "#1B2030",
        "shimmer-shine": "#262D42",
    },
    "light": {
        "bg": "#F6F7FB",
        "surface": "#FFFFFF",
        "surface-2": "#EEF0F7",
        "dropzone": "#F3F4FA",
        "dropzone-border": "#CBD0E0",
        "border": "#E3E6EF",
        "text": "#151824",
        "muted": "#5B6478",
        "accent": "#6A56F0",
        "accent-hover": "#5844DE",
        "accent-soft": "rgba(106, 86, 240, 0.14)",
        "accent-border": "rgba(106, 86, 240, 0.45)",
        "on-accent": "#FFFFFF",
        "success": "#0F9F8F",
        "success-soft": "rgba(15, 159, 143, 0.12)",
        "warning": "#B7791F",
        "warning-soft": "rgba(183, 121, 31, 0.12)",
        "paper": "#FFFDF7",
        "paper-edge": "#F1ECE0",
        "paper-text": "#2A2F3D",
        "spine-shadow": "rgba(21, 24, 36, 0.16)",
        "curl-shadow": "rgba(21, 24, 36, 0.14)",
        "cover-bg": "#FFFFFF",
        "cover-text": "#151824",
        "highlight-bg": "rgba(106, 86, 240, 0.16)",
        "shimmer-base": "#EEF0F7",
        "shimmer-shine": "#F8F9FC",
    },
}


def get_theme_tokens(theme_name: str) -> dict[str, str]:
    """Return the token dictionary for 'dark' or 'light' (defaulting to 'dark')."""
    return THEMES.get(theme_name, THEMES["dark"])


def build_css_vars(theme_name: str) -> str:
    """Serialize theme tokens into a CSS custom property declaration block."""
    tokens = get_theme_tokens(theme_name)
    return "\n".join(f"  --dm-{key}: {value};" for key, value in tokens.items())


def inject_theme(theme_name: str) -> None:
    """Inject Google Fonts, active theme CSS variables, and layout styles into Streamlit."""
    vars_block = build_css_vars(theme_name)
    color_scheme = "dark" if theme_name == "dark" else "light"

    st.markdown(
        f"""
        <link rel="preconnect" href="https://fonts.googleapis.com">
        <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
        <link href="{GOOGLE_FONTS_URL}" rel="stylesheet">
        <style>
        :root {{
          color-scheme: {color_scheme};
{vars_block}
        }}

        /* Hide default Streamlit chrome and sidebar completely */
        header[data-testid="stHeader"],
        div[data-testid="stToolbar"],
        div[data-testid="stDecoration"],
        div[data-testid="stStatusWidget"],
        section[data-testid="stSidebar"],
        button[data-testid="stSidebarCollapsedControl"],
        #MainMenu,
        footer {{
            display: none !important;
            visibility: hidden !important;
            height: 0 !important;
        }}

        /* Base app canvas */
        html, body, .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
            background-color: var(--dm-bg) !important;
            color: var(--dm-text) !important;
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif !important;
        }}

        [data-testid="stMainBlockContainer"], .block-container {{
            padding-top: 1rem !important;
            padding-bottom: 1.5rem !important;
            padding-left: 1.5rem !important;
            padding-right: 1.5rem !important;
            max-width: 1520px !important;
        }}

        h1, h2, h3, h4, .dm-heading {{
            font-family: 'Space Grotesk', sans-serif !important;
            color: var(--dm-text) !important;
            letter-spacing: -0.02em;
        }}

        p, li, span, label, div {{
            color: inherit;
        }}

        /* Slim Top Bar */
        .dm-topbar {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.75rem;
            background-color: var(--dm-surface);
            border: 1px solid var(--dm-border);
            border-radius: 14px;
            padding: 0.6rem 1rem;
            margin-bottom: 0.9rem;
            min-height: 52px;
        }}
        .dm-brand {{
            display: inline-flex;
            align-items: center;
            gap: 0.55rem;
            font-family: 'Space Grotesk', sans-serif;
            font-weight: 700;
            font-size: 1.05rem;
            color: var(--dm-text);
            white-space: nowrap;
        }}
        .dm-brand-icon {{
            width: 28px;
            height: 28px;
            border-radius: 8px;
            background: var(--dm-accent-soft);
            border: 1px solid var(--dm-accent-border);
            display: inline-flex;
            align-items: center;
            justify-content: center;
            color: var(--dm-accent);
        }}
        .dm-file-chip {{
            display: inline-flex;
            align-items: center;
            gap: 0.45rem;
            background-color: var(--dm-surface-2);
            border: 1px solid var(--dm-border);
            border-radius: 999px;
            padding: 0.28rem 0.75rem;
            font-size: 0.82rem;
            font-weight: 500;
            color: var(--dm-text);
            max-width: 260px;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }}
        .dm-status-strip {{
            font-family: 'JetBrains Mono', monospace !important;
            font-size: 0.76rem;
            color: var(--dm-muted);
            background-color: var(--dm-surface-2);
            border: 1px solid var(--dm-border);
            border-radius: 8px;
            padding: 0.3rem 0.65rem;
            white-space: nowrap;
        }}
        .dm-api-pill {{
            display: inline-flex;
            align-items: center;
            gap: 0.4rem;
            font-size: 0.78rem;
            font-weight: 500;
            padding: 0.28rem 0.65rem;
            border-radius: 999px;
            border: 1px solid var(--dm-border);
            background-color: var(--dm-surface-2);
            color: var(--dm-text);
            white-space: nowrap;
        }}
        .dm-dot {{
            width: 8px;
            height: 8px;
            border-radius: 50%;
            display: inline-block;
            flex-shrink: 0;
        }}
        .dm-dot-ok {{
            background-color: var(--dm-success);
        }}
        .dm-dot-warn {{
            background-color: var(--dm-warning);
        }}

        /* Top bar button refinements */
        div[data-testid="stHorizontalBlock"]:first-of-type .stButton > button,
        div[data-testid="stHorizontalBlock"]:first-of-type div[data-testid="stPopover"] > button {{
            background-color: var(--dm-surface-2) !important;
            color: var(--dm-text) !important;
            border: 1px solid var(--dm-border) !important;
            border-radius: 10px !important;
            font-size: 0.8rem !important;
            font-weight: 500 !important;
            min-height: 36px !important;
            padding: 0.25rem 0.7rem !important;
        }}
        div[data-testid="stHorizontalBlock"]:first-of-type .stButton > button:hover,
        div[data-testid="stHorizontalBlock"]:first-of-type div[data-testid="stPopover"] > button:hover {{
            border-color: var(--dm-accent) !important;
            color: var(--dm-accent) !important;
        }}

        /* Global Streamlit buttons */
        .stButton > button {{
            background-color: var(--dm-surface-2) !important;
            color: var(--dm-text) !important;
            border: 1px solid var(--dm-border) !important;
            border-radius: 10px !important;
            font-family: 'Inter', sans-serif !important;
            font-weight: 500 !important;
            transition: border-color 0.15s ease, background-color 0.15s ease, color 0.15s ease !important;
        }}
        .stButton > button:hover:not(:disabled) {{
            border-color: var(--dm-accent) !important;
            color: var(--dm-accent) !important;
        }}
        .stButton > button[kind="primary"] {{
            background-color: var(--dm-accent) !important;
            color: var(--dm-on-accent) !important;
            border-color: var(--dm-accent) !important;
            font-weight: 600 !important;
        }}
        .stButton > button[kind="primary"]:hover:not(:disabled) {{
            background-color: var(--dm-accent-hover) !important;
            border-color: var(--dm-accent-hover) !important;
            color: var(--dm-on-accent) !important;
        }}
        .stButton > button:disabled {{
            opacity: 0.48 !important;
            cursor: not-allowed !important;
        }}

        /* Empty-state hero */
        .dm-empty-hero {{
            max-width: 720px;
            margin: 2.25rem auto 1.25rem auto;
            text-align: center;
        }}
        .dm-empty-title {{
            font-family: 'Space Grotesk', sans-serif !important;
            font-size: clamp(2rem, 3.6vw, 2.85rem);
            font-weight: 700;
            line-height: 1.15;
            margin: 0 0 0.7rem 0;
            color: var(--dm-text);
        }}
        .dm-empty-accent {{
            color: var(--dm-accent);
        }}
        .dm-empty-sub {{
            font-size: 1rem;
            color: var(--dm-muted);
            margin: 0 auto 1.5rem auto;
            max-width: 560px;
            line-height: 1.55;
        }}

        /* Dashed dropzone styling for st.file_uploader */
        div[data-testid="stFileUploader"] {{
            background-color: var(--dm-surface) !important;
            border: 1px solid var(--dm-border) !important;
            border-radius: 16px !important;
            padding: 0.75rem !important;
        }}
        div[data-testid="stFileUploaderDropzone"] {{
            background-color: var(--dm-surface-2) !important;
            border: 2px dashed var(--dm-accent-border) !important;
            border-radius: 14px !important;
            padding: 2.1rem 1.5rem !important;
            color: var(--dm-text) !important;
        }}
        div[data-testid="stFileUploaderDropzone"]:hover {{
            border-color: var(--dm-accent) !important;
            background-color: var(--dm-accent-soft) !important;
        }}
        div[data-testid="stFileUploaderDropzoneInstructions"] span,
        div[data-testid="stFileUploaderDropzoneInstructions"] small {{
            color: var(--dm-muted) !important;
        }}
        div[data-testid="stFileUploaderDropzone"] button {{
            background-color: var(--dm-accent) !important;
            color: var(--dm-on-accent) !important;
            border: none !important;
            border-radius: 10px !important;
            font-weight: 600 !important;
        }}

        /* Split-pane rounded surface containers */
        div[data-testid="stColumn"] > div > div[data-testid="stVerticalBlockBorderWrapper"] {{
            background-color: var(--dm-surface) !important;
            border: 1px solid var(--dm-border) !important;
            border-radius: 16px !important;
            padding: 1rem 1.1rem !important;
        }}

        /* Tabs styling */
        div[data-testid="stTabs"] [data-baseweb="tab-list"] {{
            background-color: var(--dm-surface-2);
            border: 1px solid var(--dm-border);
            border-radius: 12px;
            padding: 0.25rem;
            gap: 0.25rem;
        }}
        div[data-testid="stTabs"] button[role="tab"] {{
            border-radius: 9px !important;
            color: var(--dm-muted) !important;
            font-family: 'Inter', sans-serif !important;
            font-weight: 600 !important;
            font-size: 0.86rem !important;
            padding: 0.42rem 0.9rem !important;
            border: none !important;
        }}
        div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {{
            background-color: var(--dm-surface) !important;
            color: var(--dm-text) !important;
            box-shadow: 0 1px 3px var(--dm-spine-shadow);
        }}
        div[data-testid="stTabs"] [data-baseweb="tab-highlight"],
        div[data-testid="stTabs"] [data-baseweb="tab-border"] {{
            display: none !important;
        }}

        /* Chat bubbles */
        .dm-msg-row {{
            display: flex;
            width: 100%;
            margin-bottom: 0.85rem;
        }}
        .dm-msg-row-user {{
            justify-content: flex-end;
        }}
        .dm-msg-row-assistant {{
            justify-content: flex-start;
            align-items: flex-start;
            gap: 0.65rem;
        }}
        .dm-user-bubble {{
            background-color: var(--dm-surface-2);
            border: 1px solid var(--dm-border);
            color: var(--dm-text);
            border-radius: 16px 16px 4px 16px;
            padding: 0.72rem 1rem;
            max-width: 82%;
            font-size: 0.92rem;
            line-height: 1.55;
        }}
        .dm-avatar {{
            width: 28px;
            height: 28px;
            border-radius: 9px;
            background-color: var(--dm-accent-soft);
            border: 1px solid var(--dm-accent-border);
            color: var(--dm-accent);
            display: inline-flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
            margin-top: 2px;
        }}
        .dm-assistant-bubble {{
            background-color: var(--dm-surface);
            border: 1px solid var(--dm-border);
            color: var(--dm-text);
            border-radius: 4px 16px 16px 16px;
            padding: 0.8rem 1rem;
            max-width: 90%;
            font-size: 0.92rem;
            line-height: 1.6;
        }}

        /* Inline citation pills inside assistant message */
        .dm-cite-pill {{
            display: inline-flex;
            align-items: center;
            justify-content: center;
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.72rem;
            font-weight: 600;
            padding: 0.08rem 0.42rem;
            margin: 0 0.14rem;
            border-radius: 999px;
            background-color: var(--dm-accent-soft);
            color: var(--dm-accent);
            border: 1px solid var(--dm-accent-border);
            vertical-align: middle;
        }}
        .dm-cite-pill-active {{
            background-color: var(--dm-accent);
            color: var(--dm-on-accent);
            border-color: var(--dm-accent);
        }}

        /* Source cards under assistant messages */
        .dm-sources-label {{
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.7rem;
            font-weight: 600;
            letter-spacing: 0.08em;
            color: var(--dm-muted);
            margin: 0.5rem 0 0.45rem 0;
        }}
        .dm-source-card {{
            background-color: var(--dm-surface-2);
            border: 1px solid var(--dm-border);
            border-radius: 12px;
            padding: 0.65rem 0.8rem;
            margin-bottom: 0.4rem;
        }}
        .dm-source-card-active {{
            border-color: var(--dm-accent);
            background-color: var(--dm-accent-soft);
        }}
        .dm-source-meta {{
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.74rem;
            font-weight: 600;
            color: var(--dm-accent);
            margin-bottom: 0.25rem;
        }}
        .dm-source-snippet {{
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.75rem;
            color: var(--dm-muted);
            line-height: 1.45;
        }}

        /* Insights & takeaways */
        .dm-cache-badge {{
            display: inline-flex;
            align-items: center;
            gap: 0.35rem;
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.73rem;
            color: var(--dm-success);
            background-color: var(--dm-success-soft);
            border: 1px solid var(--dm-border);
            border-radius: 999px;
            padding: 0.22rem 0.65rem;
        }}
        .dm-insight-card {{
            background-color: var(--dm-surface-2);
            border: 1px solid var(--dm-border);
            border-radius: 14px;
            padding: 1rem 1.15rem;
            font-size: 0.92rem;
            line-height: 1.65;
            color: var(--dm-text);
        }}
        .dm-takeaway-item {{
            display: flex;
            align-items: flex-start;
            gap: 0.75rem;
            background-color: var(--dm-surface-2);
            border: 1px solid var(--dm-border);
            border-radius: 12px;
            padding: 0.75rem 0.95rem;
            margin-bottom: 0.5rem;
        }}
        .dm-takeaway-num {{
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.78rem;
            font-weight: 600;
            color: var(--dm-accent);
            background-color: var(--dm-accent-soft);
            border: 1px solid var(--dm-accent-border);
            border-radius: 8px;
            min-width: 28px;
            height: 26px;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
        }}
        .dm-takeaway-body {{
            font-size: 0.9rem;
            line-height: 1.55;
            color: var(--dm-text);
        }}

        /* Shimmer / typing indicator */
        .dm-shimmer-box {{
            background-color: var(--dm-surface-2);
            border: 1px solid var(--dm-border);
            border-radius: 14px;
            padding: 0.85rem 1rem;
            margin-bottom: 0.65rem;
        }}
        .dm-shimmer-label {{
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.75rem;
            color: var(--dm-accent);
            margin-bottom: 0.5rem;
        }}
        .dm-shimmer-line {{
            height: 10px;
            border-radius: 6px;
            margin-bottom: 0.45rem;
            background: linear-gradient(
                90deg,
                var(--dm-shimmer-base) 25%,
                var(--dm-shimmer-shine) 50%,
                var(--dm-shimmer-base) 75%
            );
            background-size: 200% 100%;
            animation: dmShimmer 1.3s infinite linear;
        }}
        .dm-shimmer-line.short {{
            width: 64%;
            margin-bottom: 0;
        }}
        @keyframes dmShimmer {{
            0% {{ background-position: 200% 0; }}
            100% {{ background-position: -200% 0; }}
        }}

        /* Chat input + helper caption */
        div[data-testid="stChatInput"] {{
            background-color: var(--dm-surface-2) !important;
            border: 1px solid var(--dm-border) !important;
            border-radius: 14px !important;
        }}
        div[data-testid="stChatInput"] textarea {{
            color: var(--dm-text) !important;
            font-family: 'Inter', sans-serif !important;
        }}
        div[data-testid="stChatInput"] textarea::placeholder {{
            color: var(--dm-muted) !important;
        }}
        div[data-testid="stChatInput"] button {{
            background-color: var(--dm-accent) !important;
            color: var(--dm-on-accent) !important;
            border-radius: 10px !important;
        }}
        .dm-helper-line {{
            font-size: 0.75rem;
            color: var(--dm-muted);
            text-align: center;
            margin-top: 0.35rem;
        }}

        /* Popovers, alerts, inputs, and captions */
        div[data-testid="stPopoverBody"] {{
            background-color: var(--dm-surface) !important;
            border: 1px solid var(--dm-border) !important;
            border-radius: 14px !important;
            color: var(--dm-text) !important;
        }}
        div[data-testid="stAlert"] {{
            background-color: var(--dm-surface-2) !important;
            border: 1px solid var(--dm-border) !important;
            border-radius: 12px !important;
            color: var(--dm-text) !important;
        }}

        /* Stack cleanly on narrow screens */
        @media (max-width: 920px) {{
            [data-testid="stMainBlockContainer"], .block-container {{
                padding-left: 0.75rem !important;
                padding-right: 0.75rem !important;
            }}
            .dm-topbar {{
                flex-wrap: wrap;
            }}
        }}

        @media (prefers-reduced-motion: reduce) {{
            .dm-shimmer-line {{
                animation: none !important;
            }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def widget_overrides_css(theme: str) -> str:
    tokens = {
        "dark":  dict(surf="#11141B", surf2="#1B2030", zone="#0F1218",
                      border="#2A3042", text="#E8EAF0", muted="#9AA3B5", accent="#8E7CFF",
                      okbg="rgba(79,209,197,0.12)", okborder="rgba(79,209,197,0.40)",
                      warnbg="rgba(242,184,75,0.12)", warnborder="rgba(242,184,75,0.40)",
                      errbg="rgba(255,122,144,0.12)", errborder="rgba(255,122,144,0.40)"),
        "light": dict(surf="#FFFFFF", surf2="#EEF0F7", zone="#F3F4FA",
                      border="#CBD0E0", text="#151824", muted="#5B6478", accent="#6A56F0",
                      okbg="#E6F6F3", okborder="#A9DDD5",
                      warnbg="#FFF4DC", warnborder="#F0D08A",
                      errbg="#FFE9ED", errborder="#F2B3BF"),
    }["dark" if theme == "dark" else "light"]

    css = """
    /* Upload bar */
    .stApp [data-testid="stFileUploaderDropzone"]{
        background:__zone__ !important; border:1.5px dashed __border__ !important;}
    .stApp [data-testid="stFileUploaderDropzone"] *{color:__muted__ !important;}
    .stApp [data-testid="stFileUploaderDropzone"] svg{fill:__muted__ !important;}

    /* Upload button */
    .stApp [data-testid="stFileUploaderDropzone"] button{
        background:__surf2__ !important; border:1px solid __border__ !important;
        color:__text__ !important;}
    .stApp [data-testid="stFileUploaderDropzone"] button *{color:__text__ !important;}
    .stApp [data-testid="stFileUploaderDropzone"] button:hover{
        border-color:__accent__ !important;}

    /* Uploaded file row */
    .stApp [data-testid="stFileUploaderFile"] *{color:__text__ !important;}

    /* Settings button (popover) and expander version */
    .stApp [data-testid="stPopover"] button,
    .stApp button[data-testid="stPopoverButton"]{
        background:__surf2__ !important; border:1px solid __border__ !important;
        color:__text__ !important;}
    .stApp [data-testid="stPopover"] button *,
    .stApp button[data-testid="stPopoverButton"] *{color:__text__ !important;}
    .stApp [data-testid="stPopover"] button:hover{border-color:__accent__ !important;}
    .stApp [data-testid="stExpander"] details{
        background:__surf__ !important; border:1px solid __border__ !important;}
    .stApp [data-testid="stExpander"] summary,
    .stApp [data-testid="stExpander"] summary *{color:__text__ !important;}

    /* Settings panel that opens (rendered outside .stApp) */
    [data-testid="stPopoverBody"]{
        background:__surf__ !important; border:1px solid __border__ !important;}
    [data-testid="stPopoverBody"] p, [data-testid="stPopoverBody"] span,
    [data-testid="stPopoverBody"] label, [data-testid="stPopoverBody"] li,
    [data-testid="stPopoverBody"] h1, [data-testid="stPopoverBody"] h2,
    [data-testid="stPopoverBody"] h3{color:__text__ !important;}
    [data-testid="stPopoverBody"] [data-testid="stCaptionContainer"],
    [data-testid="stPopoverBody"] [data-testid="stCaptionContainer"] *{
        color:__muted__ !important;}

    /* Alert boxes (API key connected / missing), inside or outside the popover */
    [data-testid="stAlert"], [data-testid="stAlertContainer"]{
        background:__okbg__ !important; border:1px solid __okborder__ !important;
        border-radius:12px !important;}
    [data-testid="stAlert"] *, [data-testid="stAlertContainer"] *{
        color:__text__ !important;}
    [data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]),
    [data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]){
        background:__warnbg__ !important; border-color:__warnborder__ !important;}
    [data-testid="stAlert"]:has([data-testid="stAlertContentError"]),
    [data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]){
        background:__errbg__ !important; border-color:__errborder__ !important;}
    """
    for k, v in tokens.items():
        css = css.replace(f"__{k}__", v)
    return css
