
import streamlit as st
import os
from groq import Groq
from tavily import TavilyClient
from ai_config import IMAGE_GEN_MAX_PER_SESSION, IMAGE_GEN_MAX_REQUEST_CHARS
from answer_images import get_answer_pictures
from friendly_errors import report_error
from chat_logic import (
    HISTORY_MAX_CHARS,
    domain_of,
    build_system_message,
    is_about_shared_page,
    search_approved_with_images,
    stays_in_plain_chat,
    stream_answer,
    trim_history,
)
from book_analysis import stream_book_answer
from homework_help import REFUSAL_COPYABLE_WORK, asks_for_copyable_work
from math_format import stream_with_math_delimiters
from link_guard import allowed_source_urls, stream_without_made_up_links
from source_links import cited_sources, sources_markdown
from chat_history import (
    clear_current_chat,
    conversation_title,
    discard_last_question,
    open_conversation,
    PENDING_TITLE_KEY,
    save_current_chat,
    short_label,
    sidebar_label,
    start_new_chat,
)
from book_finder import (
    book_found_intro,
    find_and_load_book,
    find_book_request,
    with_intro,
)
from book_reader import (
    BookError,
    book_from_text,
    check_book_age_appropriate,
    load_book,
)
from gemini_client import make_client as make_gemini_client
from picture_maker import (
    CAPTION as CREATED_PICTURE_CAPTION,
    LIMIT_MESSAGE as PICTURE_LIMIT_MESSAGE,
    OFF_MESSAGE as PICTURE_MAKER_OFF_MESSAGE,
    create_picture,
    find_picture_request,
    is_configured as picture_maker_configured,
)
from safety import (
    OK,
    REFUSAL_UNCHECKED,
    REFUSAL_UNSUITABLE_BOOK,
    REFUSAL_UNSUITABLE_PICTURE,
    UNSUITABLE,
)
from theme import build_css, system_prefers_dark
from vision_analysis import (
    PictureError,
    check_picture_age_appropriate,
    prepare_picture,
    stream_picture_answer,
)
from web_reader import (
    extract_urls,
    typed_web_address,
    open_page_for_students,
    page_label,
    stream_with_page_notes,
)

# ---------------- PAGE SETTINGS ----------------

st.set_page_config(
    page_title="My Generative AI",
    page_icon="✨",
    layout="wide"
)

# ---------------- CUSTOM DESIGN ----------------


# The light/dark choice lives in st.session_state["dark_mode"] (set by the
# toggle in the sidebar) and is remembered for the whole session. On the very
# first run the toggle doesn't exist yet, so the default is light.
if "dark_mode" not in st.session_state:
    # First visit: start in step with the browser/computer setting, so the
    # page never disagrees with it. After that the Settings switch is the
    # only dark-mode control (Streamlit's own theme menu is hidden).
    st.session_state["dark_mode"] = system_prefers_dark()
dark_mode = bool(st.session_state.get("dark_mode", False))
st.markdown(build_css("dark" if dark_mode else "light"), unsafe_allow_html=True)

# ---------------- API CONNECTIONS ----------------


def get_secret(name):
    """Read a key from Streamlit secrets, falling back to environment variables."""
    value = os.environ.get(name)
    try:
        value = st.secrets.get(name, value)
    except Exception:
        pass
    return value


api_key = get_secret("GROQ_API_KEY")

if not api_key:
    st.error("Please configure your Groq API key.")
    st.stop()

client = Groq(api_key=api_key)

# Gemini is optional: it powers book and picture analysis. Without a
# key, or if Gemini fails, MY AI falls back to Groq.
gemini = make_gemini_client(get_secret("GEMINI_API_KEY"))

# Creating pictures is optional too. It needs a free Cloudflare account ID and
# API token (see the README). Without them the feature is hidden.
cloudflare_account_id = get_secret("CLOUDFLARE_ACCOUNT_ID")
cloudflare_api_token = get_secret("CLOUDFLARE_API_TOKEN")
picture_maker_ready = picture_maker_configured(
    cloudflare_account_id, cloudflare_api_token)

# Tavily is optional: without it, MY AI answers simple questions
# from general knowledge instead of stopping.
tavily_api_key = get_secret("TAVILY_API_KEY")
tavily = TavilyClient(api_key=tavily_api_key) if tavily_api_key else None

# ---------------- CHAT HISTORY ----------------

if "messages" not in st.session_state:
    st.session_state.messages = []

if "conversations" not in st.session_state:
    st.session_state.conversations = []

# ---------------- SIDEBAR ----------------

with st.sidebar:
    st.markdown("## ✨ My Generative AI")
    st.caption("Your personal AI assistant")

    if st.button("＋  New Chat", use_container_width=True):
        start_new_chat(st.session_state)
        st.rerun()

    st.markdown("### Recent conversations")

    # The list itself is drawn later in the run (see draw_chat_list), once
    # the student's new question is known, so a brand-new chat shows up in
    # the list straight away instead of one question late.
    chat_list_slot = st.container()

    # The less-needed controls live in one Settings menu at the bottom, so
    # the sidebar itself stays calm: New Chat and the recent conversations.
    with st.container(key="settings_menu"):
        with st.popover("⚙️ Settings", use_container_width=True):
            st.toggle("🌙 Dark mode", key="dark_mode")

            if st.button("Clear Current Chat", use_container_width=True):
                clear_current_chat(st.session_state)
                st.rerun()

            if tavily is None:
                st.caption("Approved-source search is off (no Tavily key).")
            if gemini is None:
                st.caption("Gemini is off (no key): books and pictures use the "
                    "Groq fallback.")
            if not picture_maker_ready:
                st.caption("Creating pictures is off (no Cloudflare key).")
            st.caption("Powered by Groq AI")

def draw_chat_list():
    """Past conversations in the sidebar, newest first. Clicking one reopens
    it (the chat on screen is saved first, so nothing is lost). The chat on
    screen is always in the list."""
    save_current_chat(st.session_state)
    saved_chats = st.session_state.conversations
    shown_chat = st.session_state.get("active_conversation")
    with chat_list_slot:
        if not saved_chats:
            st.caption("Your chats will show up here.")
        for index in reversed(range(len(saved_chats))):
            title = conversation_title(saved_chats[index])
            is_shown = index == shown_chat
            key_kind = "active" if is_shown else "other"
            if st.button(f"💬 {sidebar_label(title)}", key=f"chat_item_{key_kind}_{index}",
                         use_container_width=True,
                         help="You are in this chat" if is_shown
                         else "Open this chat"):
                if open_conversation(st.session_state, index):
                    st.rerun()


FAILED_NOTICE_KEY = "failed_question_notice"
EMPTY_ANSWER_TEXT = ("I couldn't put an answer together that time. "
                     "Please try asking again.")


def forget_failed_question(kind, text):
    """MY AI could not answer: take the question back, then draw the page
    again with a short notice. The sidebar list was drawn before the answer
    was written, with this question in it, so only a fresh run (not a second
    drawing) can show the list without it. `kind` is "error" or "warning"."""
    question = st.session_state.messages[-1]["content"]
    discard_last_question(st.session_state)
    st.session_state[FAILED_NOTICE_KEY] = {
        "question": question, "kind": kind, "text": text}
    st.rerun()


# The notice left by forget_failed_question (shown once, on the next run).
failed_notice = st.session_state.pop(FAILED_NOTICE_KEY, None)

# ---------------- MAIN SCREEN ----------------

if not st.session_state.messages and not failed_notice:

    st.markdown(
        '<div class="main-title">What can I help you with?</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">Ask questions, explore ideas, '
        'or get help with anything.</div>',
        unsafe_allow_html=True
    )

    # Pushes the ＋ button down to sit just above the message box.
    st.markdown('<div style="height: 36vh"></div>', unsafe_allow_html=True)

active_book = st.session_state.get("book")
if active_book:
    if active_book.get("basis") == "about":
        where = "from its description and reviews, not the full text"
    elif active_book.get("source_name"):
        where = f"free public-domain text from {active_book['source_name']}"
    else:
        where = (f"{active_book['kind'].upper()}, "
                 f"{len(active_book['text']):,} characters")
    st.info(f"📖 Talking about **{active_book['title']}** ({where}). "
            "Ask anything about it, or remove it to chat normally.")
    if st.button("Remove the book"):
        st.session_state.pop("book", None)
        st.session_state.pop("book_intro_pending", None)
        st.rerun()

active_page = st.session_state.get("page_context")
if active_page:
    st.info(f"🔗 Talking about the page **{page_label(active_page)}**. Ask anything about "
            "it, or remove it to chat normally.")
    if st.button("Remove the page"):
        st.session_state.pop("page_context", None)
        st.rerun()

active_picture = st.session_state.get("picture")
if active_picture:
    st.info(f"🖼️ Talking about your picture **{active_picture['name']}**. "
            "Ask anything about it, or remove it to chat normally.")
    if st.button("Remove the picture"):
        st.session_state.pop("picture", None)
        st.rerun()



def show_pictures(pictures):
    """Show the (up to three) pictures that go with an answer, with credits."""
    if not pictures:
        return
    columns = st.columns(len(pictures))
    for column, picture in zip(columns, pictures):
        with column:
            st.image(picture["data"])
            st.caption(picture["caption"])


def show_sources(sources):
    """List the approved pages an answer used as clickable links."""
    text = sources_markdown(sources)
    if text:
        st.markdown(text)


# Display previous messages

for message in st.session_state.messages:

    with st.chat_message(message["role"]):
        if message.get("image"):
            st.image(message["image"], width=260)
        st.markdown(message["content"])
        show_sources(message.get("sources"))
        show_pictures(message.get("pictures"))

if failed_notice:
    # The question stays on screen with the friendly message, as it did
    # before, even though it is no longer part of the saved chat.
    with st.chat_message("user"):
        st.markdown(failed_notice["question"])
    with st.chat_message("assistant"):
        if failed_notice["kind"] == "warning":
            st.warning(failed_notice["text"])
        else:
            st.error(failed_notice["text"])

# ---------------- ＋ MENU (analyze a website or a book) ----------------

# A small round ＋ button just above the message box, at its left corner.
with st.container(key="plus_menu"):
    with st.popover("＋", help="Analyze a website, a book or a picture"
                    + (", or create a picture" if picture_maker_ready else "")):
        tab_names = ["🔗 Website", "📚 Book", "🖼️ Picture"]
        if picture_maker_ready:
            tab_names.append("🎨 Create")
        tabs = st.tabs(tab_names)
        website_tab, book_tab, picture_tab = tabs[:3]

        with website_tab:
            st.caption(
                "Paste a link and MY AI will read the page and summarize it. "
                "It first checks that the page is suitable for students. "
                "You can also just paste a link in the chat."
            )
            website_url = st.text_input(
                "Website address", key="analyze_url",
                placeholder="https://example.com/article",
                label_visibility="collapsed",
            )
            if st.button("Analyze this page"):
                address = typed_web_address(website_url)
                if address:
                    st.session_state.pending_prompt = (
                        f"Please summarize this page and explain the main ideas: "
                        f"{address}"
                    )
                    st.session_state[PENDING_TITLE_KEY] = short_label(
                        "🔗", domain_of(address))
                    st.rerun()
                else:
                    st.warning("Please type a web address, like "
                               "https://example.com/article or nasa.gov")

        with book_tab:
            st.caption(
                "Upload a PDF, EPUB or Word (.docx) file, or paste the text, then ask "
                "questions, or ask for a summary, themes, characters or comparisons. "
                "MY AI first checks that the book is suitable for students."
            )
            if gemini is not None:
                st.caption(
                    "🔒 Book text is sent to Google Gemini (free version), and Google "
                    "may use free-version content to improve its products. Only use "
                    "books you are happy to share."
                )
            uploaded = st.file_uploader(
                "Book file", type=["pdf", "epub", "docx", "txt"], key="book_file",
                label_visibility="collapsed",
            )
            pasted = st.text_area("…or paste text here", key="book_text", height=100)
            pasted_title = st.text_input("Title (optional)", key="book_title")

            if st.button("Load this book"):
                try:
                    with st.spinner("Reading the book..."):
                        if uploaded is not None:
                            new_book = load_book(uploaded.name, uploaded.getvalue())
                        elif pasted.strip():
                            new_book = book_from_text(pasted, pasted_title)
                        else:
                            raise BookError("Upload a file or paste some text first.")
                    with st.spinner("Checking the book is suitable for students..."):
                        verdict = check_book_age_appropriate(client, new_book)
                    if verdict == OK:
                        st.session_state.book = new_book.as_state()
                        st.session_state.pop("page_context", None)
                        st.session_state.pop("picture", None)
                        st.rerun()
                    elif verdict == UNSUITABLE:
                        st.session_state.pop("book", None)
                        st.warning(REFUSAL_UNSUITABLE_BOOK)
                    else:
                        st.session_state.pop("book", None)
                        st.warning(REFUSAL_UNCHECKED)
                except BookError as error:
                    st.warning(error.message)

            st.markdown("**…or find a book by name**")
            st.caption(
                "MY AI looks for a free, legal copy (public-domain books on "
                "Project Gutenberg or Internet Archive). If the book is still "
                "under copyright, it uses the publisher's description and "
                "reviews instead, and you can upload your own copy for a "
                "deeper look."
            )
            find_title = st.text_input(
                "Book name", key="find_book_title",
                placeholder="Frankenstein by Mary Shelley",
                label_visibility="collapsed",
            )
            if st.button("Find this book"):
                if not find_title.strip():
                    st.warning("Type the name of a book first.")
                else:
                    with st.spinner("Looking for the book and checking it is "
                                    "suitable for students..."):
                        found = find_and_load_book(client, tavily, find_title)
                    if found.status == "ok":
                        st.session_state.book = found.book.as_state()
                        st.session_state.pop("page_context", None)
                        st.session_state.pop("picture", None)
                        st.session_state.book_intro_pending = True
                        st.session_state.pending_prompt = (
                            "Please give me a short overview of this book: "
                            "what it is about and its main themes.")
                        st.session_state[PENDING_TITLE_KEY] = short_label(
                            "📖", found.book.title)
                        st.rerun()
                    else:
                        st.warning(found.message)

        with picture_tab:
            st.caption(
                "Upload a PNG, JPG or WEBP picture (homework, a diagram, an "
                "animal, a place...) and ask about it. MY AI first checks "
                "that the picture is suitable for students."
            )
            if gemini is not None:
                st.caption(
                    "🔒 The picture is sent to Google Gemini (free version), and "
                    "Google may use free-version content to improve its products. "
                    "Only use pictures you are happy to share, and avoid pictures "
                    "of people's faces."
                )
            picture_file = st.file_uploader(
                "Picture file", type=["png", "jpg", "jpeg", "webp"],
                key="picture_file", label_visibility="collapsed",
            )
            picture_question = st.text_input(
                "What do you want to know about it?", key="picture_question",
                placeholder="What is in this picture? (optional)",
            )
            if st.button("Ask about this picture"):
                try:
                    if picture_file is None:
                        raise PictureError("Upload a picture first.")
                    with st.spinner("Opening the picture..."):
                        new_picture = prepare_picture(
                            picture_file.name, picture_file.getvalue())
                    with st.spinner("Checking the picture is suitable for "
                                    "students..."):
                        verdict = check_picture_age_appropriate(
                            gemini, client, new_picture)
                    if verdict == OK:
                        st.session_state.picture = new_picture.as_state()
                        st.session_state.pop("book", None)
                        st.session_state.pop("page_context", None)
                        st.session_state.pending_prompt = (
                            picture_question.strip()
                            or "What is in this picture? Please explain it simply.")
                        if not picture_question.strip():
                            st.session_state[PENDING_TITLE_KEY] = short_label(
                                "🖼️", new_picture.name)
                        st.rerun()
                    elif verdict == UNSUITABLE:
                        st.session_state.pop("picture", None)
                        st.warning(REFUSAL_UNSUITABLE_PICTURE)
                    else:
                        st.session_state.pop("picture", None)
                        st.warning(REFUSAL_UNCHECKED)
                except PictureError as error:
                    st.warning(error.message)

        if picture_maker_ready:
            with tabs[3]:
                st.caption(
                    "Describe a picture and MY AI will create it. It first "
                    "checks that your idea is suitable for students, and checks "
                    "the finished picture too."
                )
                st.caption(
                    "🔒 Your description is sent to Cloudflare to draw the "
                    "picture. Don't include real names or private details. "
                    "You can also just write in the chat: *draw a friendly "
                    "dragon*."
                )
                create_text = st.text_input(
                    "What should the picture show?", key="create_text",
                    placeholder="A friendly dragon reading a book",
                    max_chars=IMAGE_GEN_MAX_REQUEST_CHARS,
                )
                if st.button("Create this picture"):
                    if create_text.strip():
                        st.session_state.pending_prompt = (
                            f"Create a picture of {create_text.strip()}")
                        st.session_state[PENDING_TITLE_KEY] = short_label(
                            "🎨", create_text)
                        st.rerun()
                    else:
                        st.warning("Describe the picture first.")

# ---------------- USER INPUT ----------------

# A message can't be longer than the part of the chat the model reads anyway
# (chat_logic.HISTORY_MAX_CHARS), so a huge paste is stopped in the message
# box instead of being stored in the chat and silently cut later.
prompt = st.chat_input("Message My Generative AI...",
                       max_chars=HISTORY_MAX_CHARS)
if not prompt:
    # A request made with the ＋ menu (Website tab) above.
    prompt = st.session_state.pop("pending_prompt", None)
    pending_title = st.session_state.pop(PENDING_TITLE_KEY, None)
else:
    pending_title = None
    st.session_state.pop(PENDING_TITLE_KEY, None)

if prompt:

    user_message = {"role": "user", "content": prompt}
    if pending_title:
        user_message["title"] = pending_title
    # "Thanks!" or a private message ("someone is bullying me") is answered by
    # the normal chat (Groq), not by sending the whole book or picture to
    # Gemini: that wastes the free allowance, and Google may use what the free
    # version receives. A picture that has not been looked at yet still gets
    # its first question, whatever it says.
    plain_chat_only = not extract_urls(prompt) and stays_in_plain_chat(
        prompt, small_talk_too=not (
            active_picture and not active_picture.get("shown")))
    # The picture is shown once, with the first question about it.
    if (active_picture and not extract_urls(prompt) and not plain_chat_only
            and not active_picture.get("shown")):
        user_message["image"] = active_picture["data"]
        active_picture["shown"] = True
    st.session_state.messages.append(user_message)
    draw_chat_list()

    with st.chat_message("user"):
        if user_message.get("image"):
            st.image(user_message["image"], width=260)
        st.markdown(prompt)

    with st.chat_message("assistant"):

        try:
            links = extract_urls(prompt)
            page_notes = None   # set when the student shared a new link
            picture_candidates = []   # pictures found with the approved sources
            book_intro = None   # "Found: ..." line shown before a found book's answer

            # "Write my full paragraph, just give me the final answer to
            # copy": MY AI helps students learn, so it doesn't write their
            # schoolwork for them. No search and no model call is made.
            if not links and asks_for_copyable_work(prompt):
                st.markdown(REFUSAL_COPYABLE_WORK)
                st.session_state.messages.append(
                    {"role": "assistant", "content": REFUSAL_COPYABLE_WORK})
                st.stop()

            # "Draw a friendly dragon": check the idea, make the picture,
            # check the picture. (Not when the message holds a link.)
            create_request = None if links else find_picture_request(prompt)
            if create_request:
                reply = {"role": "assistant", "content": ""}
                if not picture_maker_ready:
                    reply["content"] = PICTURE_MAKER_OFF_MESSAGE
                elif (st.session_state.get("pictures_created", 0)
                        >= IMAGE_GEN_MAX_PER_SESSION):
                    reply["content"] = PICTURE_LIMIT_MESSAGE
                else:
                    with st.spinner("Checking your idea and creating the "
                                    "picture..."):
                        made = create_picture(
                            client, gemini, create_request,
                            cloudflare_account_id, cloudflare_api_token)
                    if made.generated:
                        st.session_state.pictures_created = (
                            st.session_state.get("pictures_created", 0) + 1)
                    reply["content"] = made.message
                    if made.picture is not None:
                        reply["pictures"] = [{
                            "data": made.picture.data,
                            "caption": CREATED_PICTURE_CAPTION,
                        }]
                st.markdown(reply["content"])
                show_pictures(reply.get("pictures"))
                st.session_state.messages.append(reply)
                st.stop()

            # "Analyze the book Frankenstein": find a legal copy (or, for a
            # book still under copyright, its description and reviews).
            book_query = None if links else find_book_request(prompt)
            if book_query:
                with st.spinner("Looking for the book and checking it is "
                                "suitable for students..."):
                    found = find_and_load_book(client, tavily, book_query)
                if found.status != "ok":
                    st.markdown(found.message)
                    st.session_state.messages.append(
                        {"role": "assistant", "content": found.message})
                    st.stop()
                st.session_state.book = found.book.as_state()
                st.session_state.pop("page_context", None)
                st.session_state.pop("picture", None)
                active_book = st.session_state.book
                book_intro = book_found_intro(active_book)
            elif active_book and st.session_state.pop("book_intro_pending", False):
                book_intro = book_found_intro(active_book)

            if active_book and not links and not plain_chat_only:
                # A book is loaded: answer from it (Gemini, else Groq).
                history = trim_history(st.session_state.messages[:-1])
                pieces = stream_book_answer(
                    active_book, prompt, history, gemini, client)
                if book_intro:
                    pieces = with_intro(book_intro, pieces)
                answer = st.write_stream(stream_with_math_delimiters(pieces))
                if not str(answer).strip():
                    forget_failed_question("warning", EMPTY_ANSWER_TEXT)
                else:
                    st.session_state.messages.append(
                        {"role": "assistant", "content": answer})
                st.stop()

            if active_picture and not links and not plain_chat_only:
                # A picture is loaded: answer about it (Gemini, else Groq).
                history = trim_history(st.session_state.messages[:-1])
                answer = st.write_stream(stream_with_math_delimiters(
                    stream_picture_answer(
                        active_picture, prompt, history, gemini, client)))
                if not str(answer).strip():
                    forget_failed_question("warning", EMPTY_ANSWER_TEXT)
                else:
                    st.session_state.messages.append(
                        {"role": "assistant", "content": answer})
                st.stop()

            if links:
                # A link was shared: read the page and check it is suitable
                # for students BEFORE anything is answered or summarized.
                with st.spinner("Reading the page and checking it is suitable "
                                "for students..."):
                    outcome = open_page_for_students(client, links[0])
                if outcome.status != "ok":
                    st.markdown(outcome.message)
                    st.session_state.messages.append(
                        {"role": "assistant", "content": outcome.message}
                    )
                    st.stop()
                st.session_state.page_context = outcome.page.as_context()
                # One topic at a time: the new page replaces a book or picture
                # (otherwise the next question would still be answered from
                # the book while the banner says "Talking about the page").
                st.session_state.pop("book", None)
                st.session_state.pop("book_intro_pending", None)
                st.session_state.pop("picture", None)
                page_notes = outcome.page
                retrieved_matches = []   # the page itself is the source
            elif active_page and is_about_shared_page(prompt):
                # A question about the shared page is answered from the
                # page itself: no search (saves the free Tavily allowance
                # and keeps unrelated sources out of the answer).
                retrieved_matches = []
            else:
                with st.spinner("Searching approved sources..."):
                    # Never raises: a Tavily error or empty result just means
                    # no approved sources, so the model uses general knowledge.
                    retrieved_matches, picture_candidates = (
                        search_approved_with_images(
                            tavily, prompt,
                            history=st.session_state.messages[:-1]))

            system_message = build_system_message(
                retrieved_matches, page=st.session_state.get("page_context")
            )

            # Only the most recent part of the chat is sent to the model.
            api_messages = [system_message] + trim_history(
                st.session_state.messages
            )

            # The answer appears as it is being written.
            pieces = stream_answer(client, api_messages)
            # Safety net: any link the model made up (one that wasn't in the
            # sources it was given) is removed before the student sees it.
            pieces = stream_without_made_up_links(
                pieces,
                allowed_source_urls(
                    retrieved_matches, st.session_state.get("page_context")),
            )
            if page_notes is not None:
                pieces = stream_with_page_notes(pieces, page_notes)
            answer = st.write_stream(stream_with_math_delimiters(pieces))

            if not str(answer).strip():
                forget_failed_question("warning", EMPTY_ANSWER_TEXT)
            else:
                reply = {"role": "assistant", "content": answer}
                # The approved pages the answer cited, as clickable links
                # (not for a shared page: the app already links that).
                if not links:
                    reply["sources"] = cited_sources(answer, retrieved_matches)
                    show_sources(reply["sources"])
                # Where a picture helps, show one to three of them under the
                # answer (from approved sources, each one age-checked).
                if picture_candidates and not links:
                    with st.spinner("Looking for a helpful picture..."):
                        reply["pictures"] = get_answer_pictures(
                            client, gemini, prompt, str(answer),
                            picture_candidates)
                    show_pictures(reply["pictures"])
                st.session_state.messages.append(reply)
                if links:
                    # Redraw once so the "Talking about the page" note (with
                    # its Remove button) shows up straight away.
                    st.rerun()

        except Exception as e:
            # Details go to the log; the student sees a simple message.
            forget_failed_question("error", report_error(e))

else:
    draw_chat_list()
