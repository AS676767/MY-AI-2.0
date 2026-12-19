# MY AI 2.0

MY AI is a friendly study helper for students, built with [Streamlit](https://streamlit.io/). Students ask a question and MY AI answers clearly, using pages from a list of **approved websites** (`approved_sources.py`) and linking the pages it used. Everything is kept suitable for students.

## What it can do

- **Answer questions from approved sources**, with clickable "Sources" links and sometimes a picture from the source. Simple everyday questions with no matching source are answered from general knowledge, with a short note saying so. Current news and medical, legal or financial advice are sent to a trusted source or trusted adult. Pages from community-written sites such as Fandom are labelled with a short "fans can edit this, check important facts" note.
- **Analyze any website** a student pastes (after an age check).
- **Analyze a book**: upload a PDF, EPUB or Word file, paste text, or just name a book (public-domain books are found for free).
- **Ask about a picture** that a student uploads.
- **Create pictures** from a description (needs a free Cloudflare key).
- **Dark mode**, past conversations in the sidebar, and maths shown as proper formulas.

Each feature is described in its own section below.

## Which services it uses

| Service | What for | Key | Needed? |
| --- | --- | --- | --- |
| [Groq](https://console.groq.com/keys) | Normal answers, age checks, fallbacks (model `openai/gpt-oss-120b`) | `GROQ_API_KEY` | **Yes** |
| [Tavily](https://app.tavily.com/) | Searching the approved websites | `TAVILY_API_KEY` | Recommended. Without it MY AI answers from general knowledge only |
| [Google Gemini](https://aistudio.google.com/apikey) (free tier) | Long books and understanding pictures | `GEMINI_API_KEY` | Optional. Without it Groq is used instead |
| [Cloudflare Workers AI](https://dash.cloudflare.com/sign-up) (free) | Creating pictures | `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` | Optional. Without them the Create tab is hidden |

Model names are all in `ai_config.py`, so they are easy to change.

Tavily's free plan is small, so MY AI saves your free searches: the answer to a search is remembered for an hour (so a class asking the same question uses one search), and a plain sum such as "12 x 7" is never searched. These settings are at the top of `chat_logic.py` (`SEARCH_CACHE_SECONDS`, `SEARCH_CACHE_MAX_ENTRIES`).

## Run it on your own computer

1. Install [Python 3.11 or newer](https://www.python.org/downloads/).
2. Download the code: `git clone https://github.com/AS676767/MY-AI-2.0.git` and open the folder.
3. Install the packages: `pip install -r requirements.txt` (the first time can take a minute or two).
4. Make a file called `.streamlit/secrets.toml` with your keys (see [Secrets](#secrets) below). This file is ignored by git, so it is never uploaded.
5. Start the app: `streamlit run app.py`, then open the address it prints (usually http://localhost:8501).

Keys can also be set as environment variables with the same names (for example `export GROQ_API_KEY=...`); if a name is in both places, the Streamlit secret is used.

## Put it on the internet (Streamlit Community Cloud)

1. Make sure the code is on GitHub (this repository).
2. Sign in at [share.streamlit.io](https://share.streamlit.io) with GitHub and press **Create app**.
3. Pick the repository `AS676767/MY-AI-2.0`, the branch `main` and the main file `app.py`.
4. Open **Advanced settings → Secrets** and paste your keys, written as in [Secrets](#secrets). Press **Deploy**.
5. Later, change keys under **⋮ → Settings → Secrets**; the app restarts by itself. The app also updates by itself whenever `main` changes on GitHub, so **merging a pull request is how new features go live**.

If the app is slow to start the first time, that is the packages installing. Chats, books and pictures are kept only for the visit (the session), not saved on a server.

## Secrets

Add these in Streamlit Community Cloud under **Manage app → Settings → Secrets** (or in `.streamlit/secrets.toml` locally). Never put keys in the code or in GitHub.

```
GROQ_API_KEY = "..."
TAVILY_API_KEY = "..."
GEMINI_API_KEY = "..."   # optional: books and pictures; free key from https://aistudio.google.com/apikey
CLOUDFLARE_ACCOUNT_ID = "..."   # optional: creating pictures (see "How to get the free Cloudflare key")
CLOUDFLARE_API_TOKEN = "..."    # optional: creating pictures
```

## Where things are in the code

| File | What it does |
| --- | --- |
| `app.py` | The Streamlit page: chat, sidebar and the ＋ menu |
| `approved_sources.py`, `chat_logic.py` | The approved list, the search and the prompts for answers |
| `web_reader.py`, `safety.py` | Reading a public web page safely, and the age-appropriateness checks |
| `book_reader.py`, `book_finder.py`, `book_analysis.py`, `rag.py` | Books: reading files, finding public-domain books, answering questions |
| `vision_analysis.py`, `answer_images.py`, `picture_maker.py` | Uploaded pictures, pictures in answers, creating pictures |
| `wellbeing.py` | Caring answers when a student is in trouble |
| `gemini_client.py`, `ai_config.py` | Talking to Gemini, and the model names and limits |
| `theme.py`, `chat_history.py`, `link_guard.py`, `source_links.py`, `math_format.py` | Look and feel, past chats, link checks, Sources list, formulas |
| `tests/` | Automatic tests |

## Running the tests

```
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest
```

The tests use fake Groq, Tavily, Gemini and picture services, so no API keys are needed and nothing is sent over the internet.


## Dark mode

Open **⚙️ Settings** at the bottom of the sidebar and use the **🌙 Dark mode** switch. It restyles the whole page and is remembered for the session. On the first visit it follows your browser's light/dark setting. Streamlit's own theme menu is hidden (`.streamlit/config.toml`), so this is the only dark-mode control. The look is minimal, with no solid lines: soft tints and shadows separate the parts of the page. The colours live in `theme.py`.

## Settings menu

The sidebar keeps **New Chat** and the recent conversations. Opening a past conversation brings back the book, web page or picture it was about (the 5 newest chats keep theirs; this lasts for the visit only). Everything less needed (dark mode, **Clear Current Chat**, status notes) is inside **⚙️ Settings**.

## When a student is in trouble

If a student says they want to hurt themselves, that someone is hurting or bullying them, that they are in danger, that a stranger or someone online asked them for pictures, their address or to meet (or is pressuring or blackmailing them), or that they feel hopeless, very alone, tired of living or hate themselves, MY AI answers with care first: it stays calm and kind, encourages them to tell a trusted adult (parent, teacher, school counselor), mentions 911 for immediate danger and 988 (call or text, US and Canada), and never gives methods or invents phone numbers. The rules are in `wellbeing.py` and are part of the chat, book and picture prompts. Such a message is also never sent to the Tavily search (or to Gemini). MY AI is not a replacement for a real person: the answer always points to one.

## Analyze a website

Paste a link in the chat (or open **🔗 Analyze a website** above the chat; the box also accepts a plain address such as `nasa.gov`) and MY AI reads the page and summarizes it, then keeps answering follow-up questions about it for the rest of the chat.

- Works for any public page, not only the approved sources. If the site isn't on the approved list, the answer says so.
- Before anything is summarized, a separate model call checks that the page is suitable for students. If it isn't (or the check can't be done), MY AI politely says it can't help with that website and does not show anything from it.
- Safety limits (in `web_reader.py`): only public `http`/`https` pages (nothing on private networks, even through redirects), short timeouts, a 2 MB download limit, only HTML pages, and the site's `robots.txt` is respected.
- No new key is needed. It uses the Groq key that is already set.

## Analyze a book (Gemini)

Open **📚 Analyze a book**, upload a PDF, EPUB or Word (.docx) file (or paste text) and press **Load this book**. Then ask questions, or ask for a summary, themes, characters or comparisons. Answers point to pages or chapters where they can.

- The book is first checked as suitable for students, using eight pieces spread evenly from the first page to the last (a short book is checked in full), in one model call. If it isn't suitable, MY AI politely refuses and does not use it.
- The book is read once and kept for the chat, so follow-up questions are fast. **Remove the book**, **New Chat** or **Clear Current Chat** forget it.
- With a `GEMINI_API_KEY`, the book goes to a free-tier Gemini model (names are in `ai_config.py`; check [Google's pricing page](https://ai.google.dev/gemini-api/docs/pricing) now and then and edit the list). If Gemini is busy (HTTP 429) MY AI says to try again in a minute, or "used up its free allowance for today" when Google says the per-day limit is spent. A model that has just said "too many requests" is left alone for a short while (about 30 seconds, or the wait Google asks for; 30 minutes for a daily limit) instead of being asked again on every question (`gemini_client.py`). If Gemini fails, or there is no key, MY AI cuts the book into pieces, saves them in a small in-memory ChromaDB (`rag.py`) and answers with Groq from the best-matching pieces, saying so.
- Limits: 25 MB per file, about 800,000 characters of text (longer books are cut and the answer says so). Scanned PDFs (pictures of pages) can't be read yet.
- **Privacy:** Google may use content sent through the free Gemini tier to improve its products, so the box tells people to use only books they are happy to share.
- **Doesn't do the homework for the student:** if a student asks MY AI to write a finished essay, paragraph, report or answer to copy and hand in (for example "write my full paragraph, just give me the final answer to copy"), MY AI kindly says it can't, and offers to explain the ideas, plan an outline, show how a paragraph is built with a different example, or give tips on the student's own draft. No search or AI answer is used for that message (`homework_help.py`). Normal questions, quick facts, maths answers and "help me write my essay" are still answered, and the same rule is in the prompts for chat, books and pictures for wordings the quick check misses.
- **Questions in other alphabets count as real questions:** a message in Chinese, Russian, Hindi, Arabic and so on (or just "π" or "½ + ¼") is never mistaken for small talk, so it is searched and, with a book or picture loaded, goes to Gemini like any other question.
- **Small talk and private messages stay out of Gemini:** while a book (or a picture) is loaded, a message that is only "thanks!", "ok" or a greeting is answered by the normal Groq chat instead of sending the whole book to Gemini again, which saves the free allowance. A message in which a student says something serious (for example that someone is hurting or bullying them) is also answered kindly by Groq only, and it (with MY AI's reply) is left out of the chat history that goes to Gemini with later questions.

## Find a book on the internet

Tap **＋**, open the **Book** tab and use **…or find a book by name** (add the author if you can, e.g. *Frankenstein by Mary Shelley*), or just write in the chat: *Analyze the book Frankenstein*.

- **Public-domain books** (old books anyone may read for free): MY AI finds the full text on [Project Gutenberg](https://www.gutenberg.org/) (through the free [Gutendex](https://gutendex.com/) catalogue, only books marked as not under copyright) or on a free-to-read [Internet Archive](https://archive.org/) item listed by [Open Library](https://openlibrary.org/). It then analyzes the book exactly like an uploaded one (Gemini first, Groq as the fallback), with page/chapter references. Standard Ebooks only polishes texts that are already on Project Gutenberg, so those books are found there.
- **Books still under copyright** (most modern books): nothing is downloaded. MY AI uses the publisher's description (from Open Library) and reviews and summaries from reputable sites, says clearly that the answer is based on that, lists the sources, and invites the student to upload their own copy (**＋ → Book**) for a deeper look. These answers use Groq, so no Gemini quota is used.
- The same age-appropriateness check as for uploaded books runs first. If the book isn't suitable, MY AI politely says it can't help with it.
- Downloads are only allowed from `gutenberg.org` and `archive.org`, with timeouts and size limits (`book_finder.py`). If the title matches several books, add the author's name. If a book library can't be reached, MY AI says to try again in a minute. No new key is needed (Tavily is optional and only improves the reviews for copyrighted books).

## Ask about a picture

Tap **＋**, open the **Picture** tab, upload a PNG, JPG or WEBP picture (homework, a diagram, an animal, a place...), optionally type your question, and press **Ask about this picture**. MY AI then answers, and follow-up questions keep using the same picture until you press **Remove the picture**, **New Chat** or **Clear Current Chat** (nothing needs to be uploaded again).

- The picture is first checked as suitable for students by a separate model call. If it isn't (or the check can't be done), MY AI politely says it can't help with that picture and does not use it. The check runs once per picture, not on every question.
- With a `GEMINI_API_KEY`, a free-tier Gemini vision model answers (model names in `ai_config.py`). If Gemini is busy (HTTP 429) or fails, or there is no key, a Groq vision model answers instead (`GROQ_VISION_MODELS` in `ai_config.py`: today just `qwen/qwen3.8-27b`, since Groq shut down Llama 4 Scout in July 2026; check [Groq's vision page](https://console.groq.com/docs/vision) now and then). If both are busy, MY AI says to try again in a minute.
- The file is checked to be a real PNG, JPG or WEBP picture (up to 10 MB), then shrunk to at most 1600 pixels on the long side and saved as a plain JPEG, which also removes hidden camera data such as the place where a photo was taken.
- MY AI describes what it sees but does not say who a real person is from their face.
- **Privacy:** Google may use content sent through the free Gemini tier to improve its products, so the box tells people to use only pictures they are happy to share.

## Pictures in answers

When MY AI answers from the approved sources and a picture would help (a diagram, an animal, a place...), it shows one to three pictures under the answer, each with a "Picture from ..." credit that links to where it came from. Nothing extra is needed to switch it on, and it uses the same Tavily search as the text (no extra searches).

- Only pictures that sit on an approved website, or that an approved page mentions, are considered, so each one can be credited. Nothing is shown for answers that came from general knowledge, a shared web page, a book or an uploaded picture.
- A quick model call picks the pictures that really help (it may pick none, for example for a maths fact or a greeting).
- MY AI downloads each chosen picture itself (public addresses only, robots.txt respected, size and time limits), shrinks it to a plain JPEG, and a vision model checks it is suitable for students (Groq first, Gemini as the backup). The student sees the exact picture that was checked. Any picture that is unsuitable, can't be downloaded or can't be checked is silently skipped, so the worst case is an answer with no picture.

## Create pictures (free)

Write in the chat, for example *draw a friendly dragon* or *create a picture of the water cycle*, or tap **＋ → 🎨 Create** and describe the picture. MY AI makes it and shows it with the note "Picture created by AI". (Questions like *how do I draw a cat?* are still answered normally, and so is a request that also asks for an answer, like *draw a triangle with sides 3, 4 and 5 and find its area*: that goes to the normal chat so you get the answer. To get a picture too, send the picture request on its own.)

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
