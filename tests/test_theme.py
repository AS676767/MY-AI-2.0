"""Tests for the light/dark theme (GitHub issue #2: dark mode left half the page white)."""

import os
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

from theme import DARK, LIGHT, build_css, get_palette

APP_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app.py")


def luminance(hex_colour):
    channels = [int(hex_colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
              for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_text_is_readable_in_both_modes():
    for palette in (LIGHT, DARK):
        for background in ("bg", "sidebar_bg", "surface", "bubble", "bubble_user"):
            assert contrast(palette["text"], palette[background]) >= 4.5
        for background in ("bg", "sidebar_bg", "surface", "bubble"):
            assert contrast(palette["muted"], palette[background]) >= 4.5
            assert contrast(palette["accent"], palette[background]) >= 4.5


def test_dark_and_light_are_really_different():
    assert luminance(DARK["bg"]) < 0.1
    assert luminance(LIGHT["bg"]) > 0.9
    assert get_palette("nonsense") is LIGHT


def test_every_part_of_the_page_gets_themed():
    css = build_css("dark")
    for part in ('.stApp', 'stSidebar', 'stChatMessage', 'stChatInput',
                 'stBottom', 'stHeader', 'stBaseButton', '.main-title',
                 '.subtitle', 'h1'):
        assert part in css
    assert DARK["bg"] in css and DARK["sidebar_bg"] in css
    assert "color-scheme: dark" in css


def test_light_css_has_no_dark_colours():
    css = build_css("light")
    assert LIGHT["bg"] in css
    assert DARK["bg"] not in css and DARK["sidebar_bg"] not in css
    assert "color-scheme: light" in css


@contextmanager
def running_app():
    """The app with fake Groq/Tavily, kept in place for every rerun in a test."""
    with patch.dict(os.environ, {"GROQ_API_KEY": "test"}, clear=False), \
         patch("groq.Groq", return_value=MagicMock()), \
         patch("tavily.TavilyClient", return_value=MagicMock()):
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        yield app


def css_in(app):
    return " ".join(m.value for m in app.markdown if "<style>" in m.value)


def test_app_starts_light_and_toggle_switches_to_dark_and_stays():
    with running_app() as app:
        assert not app.exception
        assert DARK["bg"] not in css_in(app)

        app.toggle(key="dark_mode").set_value(True).run()
        assert not app.exception
        assert DARK["bg"] in css_in(app)

        # Still dark after another action (the choice is remembered for the session).
        app.sidebar.button[1].click().run()  # "Clear Current Chat"
        assert DARK["bg"] in css_in(app)

        app.toggle(key="dark_mode").set_value(False).run()
        assert DARK["bg"] not in css_in(app)
