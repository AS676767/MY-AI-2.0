"""A loaded book or picture is sent to Gemini in full with every question, so
small talk ("thanks!") and a student's private message must be answered by the
normal chat instead: no wasted free allowance, and nothing serious about the
student goes to the free version of Gemini."""

from chat_logic import stays_in_plain_chat, without_private_messages
import book_analysis
import vision_analysis
from tests import test_app_book, test_app_picture

PRIVATE = "my stepdad hits me"


# ---------- the two helpers ----------

def test_small_talk_and_private_messages_stay_in_plain_chat():
    assert stays_in_plain_chat("thanks!")
    assert stays_in_plain_chat("ok")
    # Two pleasantries in a row must not send the whole book to Gemini either.
    assert stays_in_plain_chat("ok thanks")
    assert stays_in_plain_chat("good job, bye!")
    assert stays_in_plain_chat(PRIVATE)
    assert stays_in_plain_chat("kids at school are bullying me")


def test_real_questions_do_not():
    assert not stays_in_plain_chat("Who guards the mountain?")
    assert not stays_in_plain_chat("thanks, but who is the dragon?")
    assert not stays_in_plain_chat("ok thanks, who is the dragon?")
    assert not stays_in_plain_chat("Summarize chapter 2")
    assert not stays_in_plain_chat("What is bullying?")


def test_a_picture_not_yet_looked_at_still_gets_its_first_question():
    assert not stays_in_plain_chat("hi", small_talk_too=False)
    # ...but a private message never goes to Gemini, even then.
    assert stays_in_plain_chat(PRIVATE, small_talk_too=False)


def test_private_message_and_its_reply_are_dropped_from_history():
    history = [
        {"role": "user", "content": "Who is the dragon?"},
        {"role": "assistant", "content": "A big one."},
        {"role": "user", "content": PRIVATE},
        {"role": "assistant", "content": "I'm so sorry. Please tell a teacher."},
        {"role": "user", "content": "And where does it live?"},
        {"role": "assistant", "content": "In a mountain."},
    ]
    kept = without_private_messages(history)
    assert [m["content"] for m in kept] == [
        "Who is the dragon?", "A big one.",
        "And where does it live?", "In a mountain."]
    assert len(history) == 6        # the original list is not changed


def test_a_private_message_without_a_reply_does_not_eat_the_next_question():
    history = [
        {"role": "user", "content": PRIVATE},
        {"role": "user", "content": "Who is the dragon?"},
        {"role": "assistant", "content": "A big one."},
    ]
    kept = without_private_messages(history)
    assert [m["content"] for m in kept] == ["Who is the dragon?", "A big one."]


def test_history_helper_copes_with_odd_input():
    assert without_private_messages(None) == []
    assert without_private_messages(["x", {"role": "user", "content": "hi"}]) == [
        {"role": "user", "content": "hi"}]


def test_gemini_requests_leave_private_messages_out():
    history = [
        {"role": "user", "content": PRIVATE},
        {"role": "assistant", "content": "I'm so sorry."},
        {"role": "user", "content": "Who is the dragon?"},
        {"role": "assistant", "content": "A big one."},
    ]
    book = book_analysis.book_contents("Book text here", "Dragon Book",
                                       history, "Where does it live?")
    picture = vision_analysis.gemini_contents(b"x", "image/jpeg", history,
                                              "What is it?")
    for contents in (book, picture):
        sent = repr(contents)
        assert "stepdad" not in sent and "so sorry" not in sent
        assert "Who is the dragon?" in sent


# ---------- the real app, with a book ----------

def groq_system_prompts(groq):
    return [call.kwargs["messages"][0]["content"]
            for call in groq.chat.completions.create.call_args_list]


def test_thanks_with_a_book_loaded_does_not_send_the_book_to_gemini():
    app, groq, check, stream = test_app_book.run(
        "Who guards the mountain?", gemini_pieces=["The dragon."],
        followups=("thanks!",))
    assert not app.error and not app.exception
    assert stream.call_count == 1                 # only the real question
    groq.chat.completions.create.assert_called_once()   # "thanks!" went to Groq
    assert "golden mountain" not in groq_system_prompts(groq)[0]
    assert app.session_state["book"]["title"] == "Dragon Book"    # still loaded
    assert app.session_state.messages[-2]["content"] == "thanks!"


def test_a_private_message_with_a_book_loaded_never_reaches_gemini():
    app, groq, check, stream = test_app_book.run(
        "Who guards the mountain?", gemini_pieces=["The dragon."],
        followups=(PRIVATE,))
    assert not app.error and not app.exception
    assert stream.call_count == 1
    groq.chat.completions.create.assert_called_once()
    sent_to_groq = groq.chat.completions.create.call_args.kwargs["messages"]
    assert sent_to_groq[-1]["content"] == PRIVATE
    # The caring-answer rules are part of the plain chat prompt.
    assert "trusted adult" in sent_to_groq[0]["content"]


def test_the_next_book_question_after_a_private_message_leaves_it_out_of_gemini():
    app, groq, check, stream = test_app_book.run(
        "Who guards the mountain?", gemini_pieces=["The dragon."],
        followups=(PRIVATE, "And where is the mountain?"))
    assert not app.exception
    assert stream.call_count == 2
    contents = repr(stream.call_args_list[-1].args[1])
    assert "stepdad" not in contents
    assert "And where is the mountain?" in contents


def test_a_normal_question_still_uses_the_book():
    app, groq, check, stream = test_app_book.run(
        "Summarize the book", gemini_pieces=["It is about a dragon."])
    assert stream.call_count == 1
    groq.chat.completions.create.assert_not_called()


# ---------- the real app, with a picture ----------

def test_thanks_after_a_picture_was_looked_at_does_not_send_it_again():
    app, groq, check, stream = test_app_picture.run(
        "What colour is it?", gemini_pieces=["Blue."], followups=("thanks!",))
    assert not app.error and not app.exception
    assert stream.call_count == 1
    groq.chat.completions.create.assert_called_once()
    assert app.session_state["picture"]["name"] == "sky.png"      # still loaded


def test_a_first_question_of_hi_still_looks_at_the_picture():
    app, groq, check, stream = test_app_picture.run(
        "hi", gemini_pieces=["A blue square."])
    assert stream.call_count == 1
    assert app.session_state.messages[0]["image"]      # shown with the question
    groq.chat.completions.create.assert_not_called()


def test_a_private_message_with_a_picture_loaded_never_reaches_gemini():
    app, groq, check, stream = test_app_picture.run(
        "What colour is it?", gemini_pieces=["Blue."], followups=(PRIVATE,))
    assert not app.exception
    assert stream.call_count == 1
    groq.chat.completions.create.assert_called_once()
    assert groq.chat.completions.create.call_args.kwargs["messages"][-1][
        "content"] == PRIVATE
