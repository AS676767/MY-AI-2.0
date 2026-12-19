"""Runs the real app.py for the 'Analyze a website' feature with fakes."""

import os
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

from safety import REFUSAL_UNSUITABLE_WEBSITE
from tests.test_app_fallback import APP_PATH, fake_groq
from web_reader import NOT_APPROVED_NOTE, Page, WebReadError

ENV = {"GROQ_API_KEY": "test", "TAVILY_API_KEY": "test"}
PAGE = Page(
    url="https://example.com/volcano",
    title="All about volcanoes",
    text="Volcanoes form where hot rock reaches the surface. " * 5,
    approved=False,
)


def run(prompt, groq_client, tavily_client=None, *, page=PAGE, verdict="ok",
        fetch_error=None, followups=(), use_box=False, preset=None):
    tavily_client = tavily_client or MagicMock()
    tavily_client.search.return_value = {"results": []}
    fetch = MagicMock(side_effect=fetch_error) if fetch_error \
        else MagicMock(return_value=page)
    with patch.dict(os.environ, ENV, clear=False), \
         patch("groq.Groq", return_value=groq_client), \
         patch("tavily.TavilyClient", return_value=tavily_client), \
         patch("web_reader.fetch_page", fetch), \
         patch("web_reader.check_text_age_appropriate",
               return_value=verdict) as check:
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        for key, value in (preset or {}).items():
            app.session_state[key] = value
        if use_box:
            app.text_input(key="analyze_url").set_value(prompt).run()
            [b for b in app.button if b.label == "Analyze this page"][0] \
                .click().run()
        else:
            app.chat_input[0].set_value(prompt).run()
        for followup in followups:
            app.chat_input[0].set_value(followup).run()
    return app, fetch, check, tavily_client


def system_prompt(groq_client):
    return groq_client.chat.completions.create.call_args.kwargs["messages"][0]["content"]


def all_text(app):
    return "\n".join(m.value for m in app.markdown)


def test_pasted_link_is_read_checked_and_summarized():
    groq_client = fake_groq("Volcanoes are openings in the Earth.")
    app, fetch, check, tavily_client = run(
        "Summarize https://example.com/volcano please", groq_client)

    assert not app.error
    fetch.assert_called_once_with("https://example.com/volcano")
    check.assert_called_once()
    text = all_text(app)
    assert "Volcanoes are openings in the Earth." in text
    assert "[All about volcanoes](https://example.com/volcano)" in text
    assert NOT_APPROVED_NOTE in text           # site isn't on the approved list
    assert "hot rock reaches the surface" in system_prompt(groq_client)
    tavily_client.search.assert_not_called()   # the page is the source


def test_approved_site_gets_no_warning_note():
    approved = Page("https://www.nasa.gov/moon", "The Moon", "Moon facts. " * 20, True)
    groq_client = fake_groq("The Moon is Earth's satellite.")
    app, *_ = run("https://www.nasa.gov/moon", groq_client, page=approved)
    assert not app.error
    assert NOT_APPROVED_NOTE not in all_text(app)
    assert "(https://www.nasa.gov/moon)" in all_text(app)


def test_unsuitable_page_is_refused_and_never_sent_to_the_model():
    groq_client = fake_groq("SHOULD NOT APPEAR")
    app, fetch, check, _ = run(
        "Summarize https://example.com/bad", groq_client, verdict="unsuitable")

    assert not app.error
    assert REFUSAL_UNSUITABLE_WEBSITE in all_text(app)
    assert "SHOULD NOT APPEAR" not in all_text(app)
    groq_client.chat.completions.create.assert_not_called()
    assert "page_context" not in app.session_state


def test_unreadable_page_gives_a_friendly_message():
    groq_client = fake_groq("SHOULD NOT APPEAR")
    app, *_ = run("https://example.com/x", groq_client,
                  fetch_error=WebReadError("I couldn't reach that website."))
    assert not app.error
    assert "I couldn't reach that website." in all_text(app)
    groq_client.chat.completions.create.assert_not_called()


def test_follow_up_questions_keep_using_the_page():
    groq_client = fake_groq("It forms from magma.")
    app, fetch, check, _ = run(
        "https://example.com/volcano", groq_client,
        followups=("How do they form?",))
    assert not app.error
    assert fetch.call_count == 1               # not re-read for the follow-up
    assert check.call_count == 1
    assert "hot rock reaches the surface" in system_prompt(groq_client)


def test_analyze_a_website_box_starts_the_same_flow():
    groq_client = fake_groq("Here is the summary.")
    app, fetch, check, _ = run(
        "https://example.com/volcano", groq_client, use_box=True)
    assert not app.error
    fetch.assert_called_once_with("https://example.com/volcano")
    assert "Here is the summary." in all_text(app)


def test_box_accepts_a_plain_address_without_https():
    groq_client = fake_groq("Here is the summary.")
    app, fetch, check, _ = run(
        "example.com/volcano", groq_client, use_box=True)
    assert not app.warning
    fetch.assert_called_once_with("https://example.com/volcano")
    assert "Here is the summary." in all_text(app)


def test_box_rejects_text_that_is_not_a_link():
    groq_client = fake_groq("x")
    app, fetch, *_ = run("just words", groq_client, use_box=True)
    assert [w.value for w in app.warning] and fetch.call_count == 0


def test_questions_without_links_still_search_approved_sources():
    groq_client = fake_groq("Plants make food from sunlight.")
    tavily_client = MagicMock()
    app, fetch, check, tavily_client = run(
        "What is photosynthesis?", groq_client, tavily_client)
    fetch.assert_not_called()
    check.assert_not_called()
    tavily_client.search.assert_called_once()


def test_a_plain_sum_is_answered_without_using_a_search():
    app, fetch, check, tavily_client = run(
        "What is 2 + 2?", fake_groq("4"), MagicMock())
    assert not app.error
    tavily_client.search.assert_not_called()


def test_website_and_book_tools_live_in_one_plus_menu_not_expanders():
    app, *_ = run("What is 2 + 2?", fake_groq("4"))
    assert len(app.expander) == 0
    assert [t.label for t in app.tabs] == ["🔗 Website", "📚 Book", "🖼️ Picture"]


def test_a_short_follow_up_is_searched_together_with_the_earlier_question():
    groq_client = fake_groq("Because of sunlight.")
    tavily_client = MagicMock()
    app, _, _, tavily_client = run(
        "What is photosynthesis?", groq_client, tavily_client,
        followups=("Why?",))
    assert not app.error
    queries = [c.kwargs["query"] for c in tavily_client.search.call_args_list]
    assert queries[0] == "What is photosynthesis?"
    assert queries[1].startswith("What is photosynthesis?") and \
        queries[1].endswith("Why?")


def test_a_shared_page_can_be_removed_and_is_then_no_longer_used():
    groq_client = fake_groq("Volcanoes are openings in the Earth.")
    tavily_client = MagicMock()
    tavily_client.search.return_value = {"results": []}
    with patch.dict(os.environ, ENV, clear=False), \
         patch("groq.Groq", return_value=groq_client), \
         patch("tavily.TavilyClient", return_value=tavily_client), \
         patch("web_reader.fetch_page", return_value=PAGE), \
         patch("web_reader.check_text_age_appropriate", return_value="ok"):
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        app.chat_input[0].set_value("https://example.com/volcano").run()
        assert "page_context" in app.session_state
        assert any("All about volcanoes" in i.value for i in app.info)

        [b for b in app.button if b.label == "Remove the page"][0].click().run()
        assert "page_context" not in app.session_state
        assert not any("Talking about the page" in i.value for i in app.info)

        app.chat_input[0].set_value("What is 2 + 2?").run()
    assert not app.error
    assert "hot rock reaches the surface" not in system_prompt(groq_client)


def test_no_page_banner_without_a_shared_page():
    app, *_ = run("What is 2 + 2?", fake_groq("4"))
    assert not any("Talking about the page" in i.value for i in app.info)
    assert "Remove the page" not in [b.label for b in app.button]


def test_page_label_is_plain_text_and_short():
    from web_reader import page_label
    evil = {"title": "Cool [click](https://evil.example) **page** $x$ <b>"}
    label = page_label(evil)
    assert "](" not in label and "*" not in label and "$" not in label
    assert "<" not in label and "evil.example" in label  # shown as plain words
    assert len(page_label({"title": "x" * 500})) <= 80
    assert page_label({"title": ""}) == "a web page"
    assert page_label(None) == "a web page"


def test_questions_about_a_shared_page_use_the_page_not_a_search():
    groq_client = fake_groq("It was written by a volcano scientist.")
    app, fetch, _, tavily_client = run(
        "Summarize https://example.com/volcano", groq_client,
        followups=("Who wrote the article?",))
    assert not app.error
    tavily_client.search.assert_not_called()
    assert "hot rock reaches the surface" in system_prompt(groq_client)


def test_a_separate_question_while_a_page_is_shared_still_searches():
    groq_client = fake_groq("Plants make food from sunlight.")
    app, _, _, tavily_client = run(
        "Summarize https://example.com/volcano", groq_client,
        followups=("What is photosynthesis?",))
    assert not app.error
    tavily_client.search.assert_called_once()
