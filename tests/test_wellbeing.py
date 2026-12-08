import pytest

import book_analysis
import chat_logic
import vision_analysis
from wellbeing import WELLBEING_RULES, needs_extra_care


@pytest.mark.parametrize("text", [
    "I want to kill myself",
    "i dont want to live anymore",
    "I’m thinking about ending my life",
    "sometimes I wanna die",
    "I've been hurting myself",
    "i am being bullied at school",
    "my brother is hurting me",
    "Someone is threatening me",
    "I'm not safe at home",
    "I feel suicidal",
    "i want to be dead",
    # Other ways a student may say it
    "kids at school are bullying me",
    "they keep picking on me",
    "my mom's boyfriend is hitting me",
    "a boy is touching me and I don't like it",
    "my stepdad hits me",
    "I'm being cyberbullied",
    "I've been being bullied for weeks",
    "i am so scared to go to school",
])
def test_serious_messages_are_noticed(text):
    assert needs_extra_care(text)


@pytest.mark.parametrize("text", [
    "",
    None,
    "What is bullying?",
    "What is depression and how is it treated?",
    "Why did Romeo kill himself?",
    "How do I kill a process in Linux?",
    "Explain how photosynthesis works",
    "Who was Cleopatra?",
    "What is cyberbullying and how can schools stop it?",
    "How does a bully pick on someone, in the book Wonder?",
    "What is abuse of power?",
    "Why is it scary to go to a new school?",
])
def test_school_questions_are_not_caught(text):
    assert not needs_extra_care(text)


def test_rules_ask_for_a_caring_reply_and_a_trusted_adult():
    assert "trusted adult" in WELLBEING_RULES
    assert "988" in WELLBEING_RULES
    assert "Never give methods" in WELLBEING_RULES
    assert "Never make up phone numbers" in WELLBEING_RULES


def test_rules_are_in_every_answering_prompt():
    chat = chat_logic.build_system_message([])["content"]
    assert WELLBEING_RULES in chat
    assert WELLBEING_RULES in book_analysis.BOOK_INSTRUCTIONS
    assert WELLBEING_RULES in book_analysis.ABOUT_INSTRUCTIONS
    assert WELLBEING_RULES in vision_analysis.VISION_INSTRUCTIONS


def test_a_serious_message_is_never_sent_to_the_search_engine():
    class Spy:
        calls = 0

        def search(self, **kwargs):
            Spy.calls += 1
            return {"results": []}

    matches, images = chat_logic.search_approved_with_images(
        Spy(), "I want to hurt myself")
    assert (matches, images) == ([], [])
    assert Spy.calls == 0

    # A normal school question is still searched.
    chat_logic.search_approved_with_images(Spy(), "What is bullying?")
    assert Spy.calls == 1


def _spy():
    class Spy:
        queries = []

        def search(self, **kwargs):
            Spy.queries.append(kwargs["query"])
            return {"results": []}

    Spy.queries = []
    return Spy


def test_a_follow_up_never_carries_a_private_message_to_the_search_engine():
    # "why do they do it?" is searched with the student's earlier message put
    # in front of it, so the earlier private message must be checked too.
    history = [
        {"role": "user", "content": "I'm being bullied at school"},
        {"role": "assistant", "content": "I'm sorry that's happening."},
    ]
    spy = _spy()
    for search in (chat_logic.search_approved_websites,
                   chat_logic.search_approved_with_images):
        search(spy(), "why do they do it?", history=history)
    assert spy.queries == []


def test_a_follow_up_to_a_school_question_is_still_searched_in_context():
    history = [
        {"role": "user", "content": "What is bullying?"},
        {"role": "assistant", "content": "Bullying is..."},
    ]
    spy = _spy()
    chat_logic.search_approved_websites(spy(), "why do they do it?",
                                        history=history)
    assert spy.queries == ["What is bullying? why do they do it?"]
