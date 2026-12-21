# DocuMind AI – Your Intelligent Document Assistant

**TXON Generative AI Internship – Week 03, Task 03**

Upload a PDF or text file, read it as a book, and get a summary and key takeaways.

---

## Features

- **Split-Pane Workspace:** A slim top bar, an interactive 3D Document Book (`st.columns([1.15, 1])`) on the left, and a two-tab insights pane (`Summary` and `Key takeaways`, with `Summary` as the default) on the right.
- **Explicit Generate Workflow:** Uploading a PDF or TXT file stages only its metadata and shows a **Generate book** button before running text extraction and book preparation.
- **Dark & Light Themes:** Toggleable Dark (default) and Light modes powered by CSS custom properties in `ui/theme.py` with WCAG AA contrast and Google Fonts (`Space Grotesk`, `Inter`, `JetBrains Mono`, `Source Serif 4`).
- **3D Document Book:**
  - PDFs paginate 1:1 with PDF pages (showing `"No extractable text on this page"` for blank/scanned pages); TXT files paginate at ~1,800 characters on paragraph/sentence boundaries.
  - Plays a 3D cover-opening animation on generation, quickly pages through the document while generating summaries or key takeaways before resting on the first spread, and supports button and keyboard-arrow navigation.
  - Respects `prefers-reduced-motion`, virtualizes page DOM rendering for long documents, and switches to single-page mode below 700px.
- **Cached Insights:** **Summary** and **Key takeaways** generate once per document strictly from its text and persist across reruns with an explicit **Regenerate** option.

---

## Theme & Book Component Architecture

- **`ui/theme.py`**: Defines all Dark and Light color tokens (`--dm-bg`, `--dm-surface`, `--dm-surface-2`, `--dm-border`, `--dm-text`, `--dm-muted`, `--dm-accent`, `--dm-success`, `--dm-warning`, `--dm-paper`, `--dm-paper-text`) in a single dictionary, injects them as CSS variables alongside Google Fonts, and hides default Streamlit chrome.
- **`ui/book.py`**: Renders a self-contained vanilla HTML/CSS/JS component inside `streamlit.components.v1.html` (no external JS dependencies). `app.py` tracks `st.session_state["book"] = {"current_page", "mode", "status_label"}`, resetting transient `"open"` and `"skim"` modes back to `"idle"` after dispatch so unrelated reruns (theme toggle, tab switch) preserve the current spread without replaying animations.
- **`ui/layout.py`**: Renders the single-row top bar (file chip, `Replace` popover, status strip, API status pill, theme toggle, Settings popover), centered empty-state drop zone with the **Generate book** card, and split-pane **Summary** and **Key takeaways** tabs.

---

## Project Structure

```text
TXON_3/
├── .streamlit/
│   └── config.toml          # Base Streamlit configuration
├── ui/
│   ├── __init__.py
│   ├── theme.py             # Dark & Light CSS tokens + global styling
│   ├── book.py              # Self-contained 3D open-book HTML/CSS/JS component
│   └── layout.py            # Top bar, empty state, and split-pane UI
├── app.py                   # Entry point & session state orchestration
├── document_processor.py    # PDF/TXT extraction, pagination, and chunking
├── rag_pipeline.py          # Gemini API client, summary & key takeaways
├── tests/
│   └── test_documind.py     # Automated pytest suite
├── requirements.txt         # Python dependencies
├── .env.example             # Sample environment configuration
├── .gitignore               # Protects .env and cache files from git commits
└── README.md                # Project documentation
```

---

## Getting Started Locally

### 1. Install Dependencies
```bash
python -m pip install -r requirements.txt
```

### 2. Configure Your Gemini API Key
1. Get a Gemini API key from [Google AI Studio](https://aistudio.google.com/app/apikey).
2. Create a `.env` file in the project root (copy `.env.example`):
   ```env
   GEMINI_API_KEY=your_actual_gemini_api_key
   ```
   *(Uses `gemini-3.5-flash-lite` by default; you can override via `GEMINI_MODEL` in `.env`.)*

### 3. Run the Application
```bash
python -m streamlit run app.py
```
Open `http://localhost:8501` in your browser.

---

## Running Automated Tests

```bash
python -m pytest -v
```

---

## Deploying on Streamlit Community Cloud

1. Push the project to GitHub (`.gitignore` excludes `.env`).
2. Go to [share.streamlit.io](https://share.streamlit.io) and create a new app pointing to `app.py`.
3. Under **Advanced settings → Secrets**, add:
   ```toml
   GEMINI_API_KEY = "your_actual_gemini_api_key"
   ```
4. Click **Deploy**.
