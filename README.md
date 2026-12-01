# MY-AI-2.0
Better AI than 1.0 with filtered RAG

## Running the tests

```
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
```

The tests use fake Groq and Tavily clients, so no API keys are needed.

## Dark mode

Open **⚙️ Settings** at the bottom of the sidebar and use the **🌙 Dark mode** switch. It restyles the whole page and is remembered for the session. On the first visit it follows your browser's light/dark setting. Streamlit's own theme menu is hidden (`.streamlit/config.toml`), so this is the only dark-mode control. The look is minimal, with no solid lines: soft tints and shadows separate the parts of the page. The colours live in `theme.py`.

## Settings menu

The sidebar keeps **New Chat** and the recent conversations. Everything less needed (dark mode, **Clear Current Chat**, status notes) is inside **⚙️ Settings**.

## Analyze a website

Paste a link in the chat (or open **🔗 Analyze a website** above the chat) and MY AI reads the page and summarizes it, then keeps answering follow-up questions about it for the rest of the chat.

- Works for any public page, not only the approved sources. If the site isn't on the approved list, the answer says so.
- Before anything is summarized, a separate model call checks that the page is suitable for students. If it isn't (or the check can't be done), MY AI politely says it can't help with that website and does not show anything from it.
- Safety limits (in `web_reader.py`): only public `http`/`https` pages (nothing on private networks, even through redirects), short timeouts, a 2 MB download limit, only HTML pages, and the site's `robots.txt` is respected.
- No new key is needed. It uses the Groq key that is already set.

## Analyze a book (Gemini)

Open **📚 Analyze a book**, upload a PDF, EPUB or Word (.docx) file (or paste text) and press **Load this book**. Then ask questions, or ask for a summary, themes, characters or comparisons. Answers point to pages or chapters where they can.

- The book is first checked as suitable for students. If it isn't, MY AI politely refuses and does not use it.
- The book is read once and kept for the chat, so follow-up questions are fast. **Remove the book**, **New Chat** or **Clear Current Chat** forget it.
- With a `GEMINI_API_KEY`, the book goes to a free-tier Gemini model (names are in `ai_config.py`; check [Google's pricing page](https://ai.google.dev/gemini-api/docs/pricing) now and then and edit the list). If Gemini is busy (HTTP 429) MY AI says to try again in a minute. If Gemini fails, or there is no key, MY AI cuts the book into pieces, saves them in a small in-memory ChromaDB (`rag.py`) and answers with Groq from the best-matching pieces, saying so.
- Limits: 25 MB per file, about 800,000 characters of text (longer books are cut and the answer says so). Scanned PDFs (pictures of pages) can't be read yet.
- **Privacy:** Google may use content sent through the free Gemini tier to improve its products, so the box tells people to use only books they are happy to share.

## Secrets

Add these in Streamlit Community Cloud under **Manage app → Settings → Secrets** (or in `.streamlit/secrets.toml` locally):

```
GROQ_API_KEY = "..."
TAVILY_API_KEY = "..."
GEMINI_API_KEY = "..."   # optional: books (and later pictures); free key from https://aistudio.google.com/apikey
```
