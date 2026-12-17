"""MY AI does not write schoolwork for a student to copy and hand in."""

from unittest.mock import MagicMock

import pytest

from homework_help import REFUSAL_COPYABLE_WORK, asks_for_copyable_work
from safety import STUDENT_SAFETY_RULES
from tests.test_app_fallback import fake_groq, run_app

ENV = {"GROQ_API_KEY": "test", "TAVILY_API_KEY": "test"}
EXAMPLE = ("Write my full paragraph for me on how geography affects "
           "trade\u2014just give me the final answer to copy.")


@pytest.mark.parametrize("text", [
    EXAMPLE,
    "write my essay for me",
    "do my homework",
    "do my homework for me please",
    "Can you write my book report on Hatchet?",
    "write me an essay on volcanoes so I can turn it in",
    "Give me the answer to question 5 to copy and paste",
    "write the full essay about the French Revolution",
    "please write a complete paragraph on photosynthesis",
    "finish my whole worksheet for me",
    "I'll just copy it. Write a paragraph about the water cycle",
    "write my paragraph on trade, ready to submit",
    "just give me the final answer to copy",
    "WRITE MY ESSAY",
])
def test_requests_for_copy_ready_schoolwork_are_spotted(text):
    assert asks_for_copyable_work(text)


@pytest.mark.parametrize("text", [
    "How does geography affect trade?",
    "what is 7 x 8",
    "just give me the answer: 12 x 12",
    "give me the final answer to 3x+2=11",
    "how do I copy and paste an essay into Word?",
    "what's the shortcut to copy text",
    "How do I write a good paragraph?",
    "can you check my essay?",
    "help me write an essay about volcanoes",
    "help me do my homework",
    "can you help me write my essay?",
    "explain how to do my homework faster",
    "tips for writing my essay",
    "what is a paragraph",
    "write a poem about autumn",
    "write a short story about a dragon",
    "Why is copying homework wrong?",
    "give me tips for my essay",
    "What is the complete water cycle?",
    "I need to copy this recipe",
    "copy",
    "summarize this page",
    "",
    None,
])
def test_normal_questions_and_help_requests_are_left_alone(text):
    assert not asks_for_copyable_work(text)


@pytest.mark.parametrize("text", [
    "I need to turn in my essay tomorrow, how long should it be?",
    "How long should my essay be to turn in?",
    "What should I write in my essay to turn in on Friday?",
    "I have to submit my report tomorrow, can you explain what a hypothesis is?",
    "My teacher said to hand in the worksheet on Monday. What is photosynthesis?",
    "What format should I use to submit my lab report?",
    "Can you explain what a thesis statement is? I need it for the essay "
    "I'm going to submit",
    "I'm going to turn in my project tomorrow; how do I make the title page?",
    "should I copy and paste my essay into Google Docs before I submit it?",
    "Check my homework before I turn it in",
    "proofread my essay so I can submit it",
    "Can you review my paragraph? I'm going to submit it today",
    "Can you read my essay and fix the grammar so I can hand it in?",
    "give me feedback on my essay to submit",
    "I need an essay topic to submit",
    "make sure my essay is good before I submit it",
])
def test_questions_about_handing_work_in_are_not_requests_to_write_it(text):
    # Mentioning "turn in" or "submit" next to schoolwork is not enough: the
    # student must be asking MY AI to produce the work.
    assert not asks_for_copyable_work(text)


@pytest.mark.parametrize("text", [
    "Write 3 paragraphs about frogs so I can turn them in",
    "give me the answer to copy for my essay on volcanoes",
    "Hey, can you please write a paragraph on frogs so I can submit it",
    "I need an essay on the Nile to turn in",
    "I want you to write 2 paragraphs on Rome to hand in",
    "make me an essay on rainforests i can submit",
])
def test_asking_for_the_work_to_hand_in_is_still_spotted(text):
    assert asks_for_copyable_work(text)


def test_the_app_says_it_cannot_and_makes_no_search_or_model_call():
    groq_client = fake_groq("Geography affects trade because ...")
    tavily_client = MagicMock()

    app = run_app(EXAMPLE, groq_client, tavily_client, ENV)

    assert not app.error
    assert any(REFUSAL_COPYABLE_WORK in m.value for m in app.markdown)
    assert not any("Geography affects trade because" in m.value
                   for m in app.markdown)
    groq_client.chat.completions.create.assert_not_called()
    tavily_client.search.assert_not_called()
    # The question and the refusal are kept in the chat.
    assert [m["role"] for m in app.session_state.messages] == [
        "user", "assistant"]


def test_the_refusal_offers_real_help_and_is_kind():
    assert "can't write that for you to copy" in REFUSAL_COPYABLE_WORK
    assert "outline" in REFUSAL_COPYABLE_WORK
    assert "draft" in REFUSAL_COPYABLE_WORK


def test_a_normal_question_about_the_same_topic_is_still_answered():
    groq_client = fake_groq("Geography shapes trade routes.")
    tavily_client = MagicMock()
    tavily_client.search.return_value = {"results": []}

    app = run_app("How does geography affect trade?", groq_client,
                  tavily_client, ENV)

    assert any("Geography shapes trade routes." in m.value
               for m in app.markdown)
    groq_client.chat.completions.create.assert_called()


def test_the_next_message_after_the_refusal_is_answered_normally():
    groq_client = fake_groq("Start with the main ideas.")
    tavily_client = MagicMock()
    tavily_client.search.return_value = {"results": []}

    app = run_app(EXAMPLE, groq_client, tavily_client, ENV,
                  followups=["OK, can you explain the main ideas?"])

    assert any("Start with the main ideas." in m.value for m in app.markdown)


def test_every_prompt_also_carries_the_schoolwork_rule():
    # For wordings the quick check misses, the model itself is told not to
    # write the student's assignment (chat, books and pictures all use this).
    assert "never do their assignment for them" in STUDENT_SAFETY_RULES
    assert "Quick facts" in STUDENT_SAFETY_RULES
