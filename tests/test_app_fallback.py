"""Runs the real app.py with Groq and Tavily replaced by fakes."""

import os
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

APP_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app.py")


def fake_groq(answer):
    client = MagicMock()
    reply = MagicMock()
    reply.choices = [MagicMock()]
    reply.choices[0].message.content = answer
    client.chat.completions.create.return_value = reply
    return client


def run_app(question, groq_client, tavily_client, env):
    with patch.dict(os.environ, env, clear=False), \
         patch("groq.Groq", return_value=groq_client), \
         patch("tavily.TavilyClient", return_value=tavily_client):
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        app.chat_input[0].set_value(question).run()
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
