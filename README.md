# MY-AI-2.0
Better AI than 1.0 with filtered RAG

## Running the tests

```
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
```

The tests use fake Groq and Tavily clients, so no API keys are needed.

## Dark mode

Use the **🌙 Dark mode** switch in the sidebar. It restyles the whole page and is remembered for the session. The colours live in `theme.py`.

## Analyze a website

Paste a link in the chat (or open **🔗 Analyze a website** above the chat) and MY AI reads the page and summarizes it, then keeps answering follow-up questions about it for the rest of the chat.

- Works for any public page, not only the approved sources. If the site isn't on the approved list, the answer says so.
- Before anything is summarized, a separate model call checks that the page is suitable for students. If it isn't (or the check can't be done), MY AI politely says it can't help with that website and does not show anything from it.
- Safety limits (in `web_reader.py`): only public `http`/`https` pages (nothing on private networks, even through redirects), short timeouts, a 2 MB download limit, only HTML pages, and the site's `robots.txt` is respected.
- No new key is needed. It uses the Groq key that is already set.
