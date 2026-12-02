"""Formulas in answers are written in LaTeX with dollar signs (issue #21)."""

import chat_logic
import book_analysis
import vision_analysis
from math_format import (
    MATH_RULES,
    stream_with_math_delimiters,
    with_math_delimiters,
)


def stream(*pieces):
    return "".join(stream_with_math_delimiters(iter(pieces)))


def test_every_answering_prompt_asks_for_latex():
    chat = chat_logic.build_system_message([])["content"]
    assert MATH_RULES in chat
    assert "LaTeX" in chat
    assert MATH_RULES in book_analysis.BOOK_INSTRUCTIONS
    assert MATH_RULES in book_analysis.ABOUT_INSTRUCTIONS
    assert MATH_RULES in vision_analysis.VISION_INSTRUCTIONS


def test_prompt_keeps_money_signs_from_becoming_formulas():
    assert "\\$5" in MATH_RULES


def test_inline_parentheses_style_becomes_dollar_signs():
    assert with_math_delimiters(r"Area is \( \pi r^2 \) here") == (
        "Area is $\\pi r^2$ here")


def test_bracket_style_becomes_a_block_formula():
    out = with_math_delimiters(r"So: \[ a^2 + b^2 = c^2 \] done")
    assert "$$\na^2 + b^2 = c^2\n$$" in out
    assert out.startswith("So:") and out.rstrip().endswith("done")


def test_dollar_style_and_plain_text_are_left_alone():
    text = "Use $x^2$ and $$y = 2$$. It costs \\$5. 2 + 3 = 5. C:\\temp"
    assert with_math_delimiters(text) == text


def test_formula_split_across_pieces_is_fixed():
    out = stream("Value ", "\\", "(x", "^2 ", "\\", ")", " ok")
    assert out == "Value $x^2$ ok"


def test_text_before_a_formula_streams_without_waiting():
    pieces = list(stream_with_math_delimiters(iter(["Hello ", "\\(a"])))
    assert pieces[0] == "Hello "


def test_unfinished_formula_is_shown_unchanged_at_the_end():
    assert stream("Look: \\(x + ") == "Look: \\(x + "
    assert stream("trailing \\") == "trailing \\"


def test_empty_formula_is_dropped_and_empty_stream_is_fine():
    assert with_math_delimiters("a \\(\\) b") == "a  b"
    assert list(stream_with_math_delimiters(iter([]))) == []


def test_runaway_formula_is_not_held_forever():
    long = "x" * 3000
    out = stream("\\(", long)
    assert out == "\\(" + long


def test_app_shows_and_keeps_formulas_in_dollar_style():
    from tests.test_app_fallback import fake_groq, run_app, system_prompt_sent
    from unittest.mock import MagicMock

    groq_client = fake_groq(
        r"The area is \( A = \pi r^2 \). Or \[ c^2 = a^2 + b^2 \]")
    tavily_client = MagicMock()
    tavily_client.search.return_value = {"results": []}

    app = run_app(
        "Area of a circle?", groq_client, tavily_client,
        {"GROQ_API_KEY": "test", "TAVILY_API_KEY": "test"},
    )

    assert not app.error
    shown = " ".join(m.value for m in app.markdown)
    assert "$A = \\pi r^2$" in shown
    assert "$$\nc^2 = a^2 + b^2\n$$" in shown
    assert "\\(" not in app.session_state.messages[-1]["content"]
    assert "LaTeX" in system_prompt_sent(groq_client)
