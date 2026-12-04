"""Runs the real app.py with Groq and Tavily replaced by fakes."""

import os
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

APP_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app.py")


def fake_chunk(text):
    chunk = MagicMock()
    chunk.choices = [MagicMock()]
    chunk.choices[0].delta.content = text
    return chunk


def fake_groq(answer):
    """A fake Groq client that streams `answer` back in small pieces."""
    client = MagicMock()
    pieces = [answer[i:i + 5] for i in range(0, len(answer), 5)]
    client.chat.completions.create.side_effect = (
        lambda **kwargs: iter([fake_chunk(p) for p in pieces])
    )
    return client


def run_app(question, groq_client, tavily_client, env, followups=()):
    with patch.dict(os.environ, env, clear=False), \
         patch("groq.Groq", return_value=groq_client), \
         patch("tavily.TavilyClient", return_value=tavily_client):
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        app.chat_input[0].set_value(question).run()
        for followup in followups:
            app.chat_input[0].set_value(followup).run()
    return app


def system_prompt_sent(groq_client):
    messages = groq_client.chat.completions.create.call_args.kwargs["messages"]
    return messages[0]["content"]


def test_tavily_error_still_gives_an_answer():
    groq_client = fake_groq("2 + 2 = 4")
    tavily_client = MagicMock()
    tavily_client.search.side_effect = RuntimeError("Tavily is down")

    app = run_app(
        "What is 2 + 2?", groq_client, tavily_client,
        {"GROQ_API_KEY": "test", "TAVILY_API_KEY": "test"},
    )

    assert not app.error
    assert any("2 + 2 = 4" in m.value for m in app.markdown)
    assert "general knowledge" in system_prompt_sent(groq_client)


def test_approved_sources_are_passed_to_the_model():
    groq_client = fake_groq("The Moon orbits Earth. Sources: https://www.nasa.gov/moon")
    tavily_client = MagicMock()
    tavily_client.search.return_value = {"results": [
        {"url": "https://www.nasa.gov/moon", "content": "The Moon orbits Earth."}
    ]}

    app = run_app(
        "What is the Moon?", groq_client, tavily_client,
        {"GROQ_API_KEY": "test", "TAVILY_API_KEY": "test"},
    )

    assert not app.error
    assert "https://www.nasa.gov/moon" in system_prompt_sent(groq_client)


def test_made_up_links_are_removed_but_real_source_links_stay():
    answer = ("The Moon orbits Earth. Learn more at https://invented-moon.com/x "
              "or see [NASA](https://www.nasa.gov/moon).\n\n"
              "Sources:\n- https://www.nasa.gov/moon\n- https://fake.org/moon\n")
    groq_client = fake_groq(answer)
    tavily_client = MagicMock()
    tavily_client.search.return_value = {"results": [
        {"url": "https://www.nasa.gov/moon", "content": "The Moon orbits Earth."}
    ]}

    app = run_app(
        "What is the Moon?", groq_client, tavily_client,
        {"GROQ_API_KEY": "test", "TAVILY_API_KEY": "test"},
    )

    assert not app.error
    shown = app.session_state["messages"][-1]["content"]
    assert "invented-moon" not in shown and "fake.org" not in shown
    assert "[NASA](https://www.nasa.gov/moon)" in shown
    assert "- https://www.nasa.gov/moon" in shown
    assert "The Moon orbits Earth." in shown


def test_missing_tavily_key_falls_back_instead_of_stopping():
    groq_client = fake_groq("Hello! How can I help?")
    env = {"GROQ_API_KEY": "test"}
    saved = os.environ.pop("TAVILY_API_KEY", None)
    try:
        app = run_app("Hi!", groq_client, MagicMock(), env)
    finally:
        if saved is not None:
            os.environ["TAVILY_API_KEY"] = saved

    assert not app.error
    assert any("Hello! How can I help?" in m.value for m in app.markdown)


def test_answer_is_streamed_with_a_large_token_limit():
    groq_client = fake_groq("Plants make food using sunlight.")
    app = run_app(
        "How do plants eat?", groq_client, MagicMock(),
        {"GROQ_API_KEY": "test"},
    )

    kwargs = groq_client.chat.completions.create.call_args.kwargs
    assert kwargs["stream"] is True
    assert kwargs["max_tokens"] >= 2000
    assert any("Plants make food using sunlight." in m.value
               for m in app.markdown)
    assert [m["role"] for m in app.session_state["messages"]] == [
        "user", "assistant"
    ]


def test_only_recent_history_is_sent_to_the_model():
    groq_client = fake_groq("ok")
    followups = [f"question {i}" for i in range(1, 12)]
    app = run_app(
        "question 0", groq_client, MagicMock(),
        {"GROQ_API_KEY": "test"}, followups=followups,
    )

    sent = groq_client.chat.completions.create.call_args.kwargs["messages"]
    assert sent[0]["role"] == "system"
    assert len(sent) <= 11  # system message + at most 10 chat messages
    assert sent[-1] == {"role": "user", "content": "question 11"}
    assert all(m["content"] != "question 0" for m in sent)
    # ...but the whole chat is still shown on screen.
    assert len(app.session_state["messages"]) == 24


def test_empty_answer_shows_a_friendly_message_and_is_not_saved():
    groq_client = fake_groq("")
    app = run_app(
        "Hello?", groq_client, MagicMock(), {"GROQ_API_KEY": "test"},
    )

    assert not app.error
    assert any("asking again" in w.value for w in app.warning)
    assert app.session_state["messages"] == []


def test_error_while_answering_is_shown_and_the_question_is_dropped():
    groq_client = MagicMock()
    groq_client.chat.completions.create.side_effect = RuntimeError("boom")
    app = run_app(
        "Hello?", groq_client, MagicMock(), {"GROQ_API_KEY": "test"},
    )

    assert len(app.error) == 1
    assert app.session_state["messages"] == []


def test_empty_model_reply_shows_a_friendly_message_after_one_retry():
    groq_client = MagicMock()
    groq_client.chat.completions.create.side_effect = lambda **kw: iter([])
    app = run_app(
        "How do plants eat?", groq_client, MagicMock(),
        {"GROQ_API_KEY": "test"},
    )

    assert groq_client.chat.completions.create.call_count == 2
    assert not app.error
    assert any("couldn't put an answer together" in w.value
               for w in app.warning)
    assert app.session_state["messages"] == []


def test_cited_approved_pages_are_listed_as_clickable_sources():
    groq_client = fake_groq(
        "The Moon orbits Earth.\n\nSources:\n- https://www.nasa.gov/moon")
    tavily_client = MagicMock()
    tavily_client.search.return_value = {"results": [
        {"url": "https://www.nasa.gov/moon", "content": "The Moon orbits Earth."}
    ]}

    app = run_app(
        "What is the Moon?", groq_client, tavily_client,
        {"GROQ_API_KEY": "test", "TAVILY_API_KEY": "test"},
    )

    assert not app.error
    listed = [m.value for m in app.markdown if m.value.startswith("**Sources**")]
    assert len(listed) == 1
    assert "[nasa.gov/moon](https://www.nasa.gov/moon)" in listed[0]


def test_general_knowledge_answer_shows_no_sources_list():
    groq_client = fake_groq("2 + 2 = 4")
    tavily_client = MagicMock()
    tavily_client.search.return_value = {"results": []}

    app = run_app(
        "What is 2 + 2?", groq_client, tavily_client,
        {"GROQ_API_KEY": "test", "TAVILY_API_KEY": "test"},
    )

    assert not app.error
    assert not [m for m in app.markdown if m.value.startswith("**Sources**")]


def test_a_greeting_is_answered_without_searching():
    groq_client = fake_groq("Hello! How can I help you today?")
    tavily_client = MagicMock()
    tavily_client.search.return_value = {"results": []}

    app = run_app(
        "Hi!", groq_client, tavily_client,
        {"GROQ_API_KEY": "test", "TAVILY_API_KEY": "test"},
    )

    assert not app.error
    assert any("Hello! How can I help" in m.value for m in app.markdown)
    tavily_client.search.assert_not_called()
