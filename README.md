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

## Find a book on the internet

Tap **＋**, open the **Book** tab and use **…or find a book by name** (add the author if you can, e.g. *Frankenstein by Mary Shelley*), or just write in the chat: *Analyze the book Frankenstein*.

- **Public-domain books** (old books anyone may read for free): MY AI finds the full text on [Project Gutenberg](https://www.gutenberg.org/) (through the free [Gutendex](https://gutendex.com/) catalogue, only books marked as not under copyright) or on a free-to-read [Internet Archive](https://archive.org/) item listed by [Open Library](https://openlibrary.org/). It then analyzes the book exactly like an uploaded one (Gemini first, Groq as the fallback), with page/chapter references. Standard Ebooks only polishes texts that are already on Project Gutenberg, so those books are found there.
- **Books still under copyright** (most modern books): nothing is downloaded. MY AI uses the publisher's description (from Open Library) and reviews and summaries from reputable sites, says clearly that the answer is based on that, lists the sources, and invites the student to upload their own copy (**＋ → Book**) for a deeper look. These answers use Groq, so no Gemini quota is used.
- The same age-appropriateness check as for uploaded books runs first. If the book isn't suitable, MY AI politely says it can't help with it.
- Downloads are only allowed from `gutenberg.org` and `archive.org`, with timeouts and size limits (`book_finder.py`). If the title matches several books, add the author's name. If a book library can't be reached, MY AI says to try again in a minute. No new key is needed (Tavily is optional and only improves the reviews for copyrighted books).

## Ask about a picture

Tap **＋**, open the **Picture** tab, upload a PNG, JPG or WEBP picture (homework, a diagram, an animal, a place...), optionally type your question, and press **Ask about this picture**. MY AI then answers, and follow-up questions keep using the same picture until you press **Remove the picture**, **New Chat** or **Clear Current Chat** (nothing needs to be uploaded again).

- The picture is first checked as suitable for students by a separate model call. If it isn't (or the check can't be done), MY AI politely says it can't help with that picture and does not use it. The check runs once per picture, not on every question.
- With a `GEMINI_API_KEY`, a free-tier Gemini vision model answers (model names in `ai_config.py`). If Gemini is busy (HTTP 429) or fails, or there is no key, a Groq vision model answers instead (`GROQ_VISION_MODELS` in `ai_config.py`; check [Groq's vision page](https://console.groq.com/docs/vision) now and then). If both are busy, MY AI says to try again in a minute.
- The file is checked to be a real PNG, JPG or WEBP picture (up to 10 MB), then shrunk to at most 1600 pixels on the long side and saved as a plain JPEG, which also removes hidden camera data such as the place where a photo was taken.
- MY AI describes what it sees but does not say who a real person is from their face.
- **Privacy:** Google may use content sent through the free Gemini tier to improve its products, so the box tells people to use only pictures they are happy to share.

## Pictures in answers

When MY AI answers from the approved sources and a picture would help (a diagram, an animal, a place...), it shows one to three pictures under the answer, each with a "Picture from ..." credit that links to where it came from. Nothing extra is needed to switch it on, and it uses the same Tavily search as the text (no extra searches).

- Only pictures that sit on an approved website, or that an approved page mentions, are considered, so each one can be credited. Nothing is shown for answers that came from general knowledge, a shared web page, a book or an uploaded picture.
- A quick model call picks the pictures that really help (it may pick none, for example for a maths fact or a greeting).
- MY AI downloads each chosen picture itself (public addresses only, robots.txt respected, size and time limits), shrinks it to a plain JPEG, and a vision model checks it is suitable for students (Groq first, Gemini as the backup). The student sees the exact picture that was checked. Any picture that is unsuitable, can't be downloaded or can't be checked is silently skipped, so the worst case is an answer with no picture.

## Create pictures (free)

Write in the chat, for example *draw a friendly dragon* or *create a picture of the water cycle*, or tap **＋ → 🎨 Create** and describe the picture. MY AI makes it and shows it with the note "Picture created by AI". (Questions like *how do I draw a cat?* are still answered normally.)

- **Which service?** Google's [Gemini pricing page](https://ai.google.dev/gemini-api/docs/pricing) lists every Gemini and Imagen image model as "Not available" on the free tier (checked December 2026), so MY AI uses **Cloudflare Workers AI** with the FLUX.1 schnell model. It has a free allowance of 10,000 "neurons" a day (hundreds of small pictures), resets every day, and needs no credit card. The model and settings are in `ai_config.py` (`IMAGE_GEN_MODEL`). If a Gemini image model ever becomes free, check the pricing page again and swap it in.
- **Safety (three layers, all "fail closed", meaning that if a check can't be done, nothing is shown):** (1) before anything is made, a separate model call checks the description is suitable for students (no nudity, violence, scary scenes, drugs, hate, real named people, fake documents, or attempts to give MY AI new instructions); (2) the description is wrapped in a "friendly, family-friendly illustration for school students" instruction; (3) the finished picture is checked again by a vision model (Groq first, Gemini as backup), the same check used for uploaded pictures, and is only shown if it passes. Cloudflare's FLUX model has no safety setting of its own, which is why MY AI adds these checks. Unsuitable requests get a polite refusal.
- **Limits:** 6 pictures per visit (`IMAGE_GEN_MAX_PER_SESSION`) so one person can't use up the free daily allowance, and descriptions up to 400 characters. If the daily allowance is used up, MY AI says to try again later.
- **No key?** Without the two Cloudflare secrets, the **🎨 Create** tab is hidden, and if someone asks for a drawing in the chat, MY AI says picture creating isn't switched on yet. Nothing crashes.
- **Privacy:** the description is sent to Cloudflare (and to Groq for the safety check), so the Create tab tells students not to include real names or private details.

### How to get the free Cloudflare key (step by step)

1. Go to [dash.cloudflare.com/sign-up](https://dash.cloudflare.com/sign-up) and make a free account (a normal email and password; no credit card). Confirm your email.
2. Find your **Account ID**: after signing in, open **Workers & Pages** (left menu) → **Overview**. The **Account ID** is on the right side; click to copy it. It is 32 letters and numbers. (It is also the long code in the address bar after `dash.cloudflare.com/`.)
3. Make an **API token**: open [dash.cloudflare.com/profile/api-tokens](https://dash.cloudflare.com/profile/api-tokens) → **Create Token** → find the **Workers AI** template and press **Use template** → **Continue to summary** → **Create Token**. Copy the token straight away: Cloudflare shows it only once.
4. Add both to your Streamlit secrets: open your app on [share.streamlit.io](https://share.streamlit.io) → the **⋮** next to the app → **Settings** → **Secrets**, add these two lines, and press **Save** (the app restarts by itself):

   ```
   CLOUDFLARE_ACCOUNT_ID = "paste the Account ID here"
   CLOUDFLARE_API_TOKEN = "paste the token here"
   ```

5. Open the app: the **＋** menu now has a **🎨 Create** tab. Try *draw a friendly dragon*.

Never put these keys in the code or in GitHub. For local use, put the same two lines in `.streamlit/secrets.toml` (which is not uploaded to GitHub).

## Secrets

Add these in Streamlit Community Cloud under **Manage app → Settings → Secrets** (or in `.streamlit/secrets.toml` locally):

```
GROQ_API_KEY = "..."
TAVILY_API_KEY = "..."
GEMINI_API_KEY = "..."   # optional: books and pictures; free key from https://aistudio.google.com/apikey
CLOUDFLARE_ACCOUNT_ID = "..."   # optional: creating pictures (see "How to get the free Cloudflare key")
CLOUDFLARE_API_TOKEN = "..."    # optional: creating pictures
```
