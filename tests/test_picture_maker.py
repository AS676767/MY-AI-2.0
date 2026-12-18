"""Tests for creating pictures (P10). Cloudflare, Groq and Gemini are all faked."""

import base64
import io
from unittest.mock import MagicMock, patch

import pytest
import requests
from PIL import Image

import picture_maker
from picture_maker import (
    BUSY_MESSAGE,
    EMPTY_MESSAGE,
    FAILED_MESSAGE,
    OFF_MESSAGE,
    create_picture,
    find_picture_request,
    is_configured,
)
from safety import (
    REFUSAL_UNCHECKED,
    REFUSAL_UNSUITABLE_REQUEST,
    REFUSAL_UNSUITABLE_RESULT,
)

ACCOUNT = "0123456789abcdef0123456789abcdef"
TOKEN = "secret-token-value"


def jpeg_bytes():
    buffer = io.BytesIO()
    Image.new("RGB", (64, 48), "green").save(buffer, format="JPEG")
    return buffer.getvalue()


def good_response(raw=None):
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {
        "success": True, "errors": [],
        "result": {"image": base64.b64encode(raw or jpeg_bytes()).decode()},
    }
    return response


def error_response(status, codes=()):
    response = MagicMock()
    response.status_code = status
    response.json.return_value = {
        "success": False, "result": None,
        "errors": [{"code": c, "message": "x"} for c in codes],
    }
    return response


def make(description="a friendly dragon", *, request_verdict="ok",
         picture_verdict="ok", post=None, account=ACCOUNT, token=TOKEN):
    post = post or MagicMock(return_value=good_response())
    with patch("picture_maker.check_picture_request_age_appropriate",
               return_value=request_verdict) as request_check, \
         patch("picture_maker.check_picture_age_appropriate",
               return_value=picture_verdict) as picture_check, \
         patch("picture_maker.requests.post", post):
        result = create_picture(MagicMock(), None, description, account, token)
    return result, post, request_check, picture_check


# ---------- recognizing requests ----------

@pytest.mark.parametrize("text, expected", [
    ("draw a cat", "a cat"),
    ("Draw me a friendly dragon!", "a friendly dragon"),
    ("create a picture of a volcano erupting", "a volcano erupting"),
    ("Please make an image of the water cycle.", "the water cycle"),
    ("can you generate a cartoon of a robot teacher", "a cartoon of a robot teacher"),
    ("show me a picture of the solar system", "the solar system"),
    ("make a poster about recycling", "a poster about recycling"),
    ("I want you to paint a sunset over the sea", "a sunset over the sea"),
    ("Create a nice drawing of a lion", "a lion"),
])
def test_drawing_requests_are_recognized(text, expected):
    assert find_picture_request(text) == expected


@pytest.mark.parametrize("text", [
    "how do I draw a cat?",
    "what is a picture of speech?",
    "draw a conclusion from this paragraph",
    "make a summary of the book",
    "create a table of the planets",
    "Who painted the Mona Lisa?",
    "hello",
    "",
    "draw a cat https://example.com/cat",
    "draw",
    "x" * 700,
])
def test_other_messages_are_not_drawing_requests(text):
    assert find_picture_request(text) is None


@pytest.mark.parametrize("text", [
    # Writing help that uses the word "draw", "sketch", "paint" or "illustrate".
    "Draw an analogy between the heart and a pump",
    "draw a connection between the two characters",
    "draw a contrast between cats and dogs",
    "Draw a similarity between mitosis and meiosis",
    "draw a lesson from the story",
    "Sketch an outline of my essay on the Roman Empire",
    "sketch a rough draft of an essay",
    "sketch a plan for my study schedule",
    "illustrate the idea of gravity in a short paragraph",
    "illustrate a point with an example",
    "Illustrate an example of a metaphor",
    "illustrate the difference between speed and velocity",
    # Maths and chance.
    "draw a random number",
    "draw a sample of 5 cards",
    # Figures of speech.
    "Paint a picture with words about the ocean",
    "paint a picture of the ocean using only words",
    "draw a picture in the reader's mind",
    "Create a picture of a cat in words",
])
def test_writing_and_maths_requests_are_not_drawing_requests(text):
    assert find_picture_request(text) is None


@pytest.mark.parametrize("text, expected", [
    ("sketch an outline of Canada", "an outline of Canada"),
    ("draw a diagram of a plant cell", "a diagram of a plant cell"),
    ("draw a timeline of WW2", "a timeline of WW2"),
    ("illustrate a cat", "a cat"),
    ("illustrate the water cycle", "the water cycle"),
    ("sketch a floor plan of a house", "a floor plan of a house"),
    ("draw a picture of a character in a story", "a character in a story"),
    ("paint a sunset over the sea", "a sunset over the sea"),
])
def test_real_drawing_requests_that_look_a_bit_like_writing_still_work(text, expected):
    assert find_picture_request(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("draw a cat for me", "a cat"),
    ("draw a cat for me please", "a cat"),
    ("make an illustration of a frog please", "a frog"),
    ("Draw a cat, thanks!", "a cat"),
    ("can you please draw a dog for me?", "a dog"),
    ("draw a picture of a castle pls", "a castle"),
    ("draw a picture of a cat if you can", "a cat"),
    ("draw a picture of a cat please, thank you", "a cat"),
    # Polite words inside the idea, or the whole idea, are left alone.
    ("draw the thank you card", "the thank you card"),
    ("draw a cat please and make it blue", "a cat please and make it blue"),
    ("draw a picture of a clock showing now", "a clock showing now"),
    ("draw a picture of please", "please"),
])
def test_polite_words_at_the_end_are_not_part_of_the_picture(text, expected):
    assert find_picture_request(text) == expected


@pytest.mark.parametrize("text", [
    # A drawing AND an answer: the answer part must not be sent to the picture
    # maker, and the student must still get the answer from the normal chat.
    "draw a triangle with sides 3, 4 and 5 and find its area",
    "Draw a right triangle and calculate the hypotenuse",
    "draw a cat and tell me its name",
    "draw the water cycle, then explain each step",
    "create a picture of a volcano and describe how it erupts",
    "Please draw a plant cell. Then write what each part does",
    "make an image of the solar system and list the planets",
    "draw a number line and solve 3 + 4",
    "sketch a map of Canada; summarize its provinces",
])
def test_a_drawing_that_also_asks_for_an_answer_goes_to_the_normal_chat(text):
    assert find_picture_request(text) is None


@pytest.mark.parametrize("text, expected", [
    # Words after "and" that are part of the picture are still drawn.
    ("draw a boy and a girl", "a boy and a girl"),
    ("draw a cat and a dog playing", "a cat and a dog playing"),
    ("draw a wizard and give him a pointy hat", "a wizard and give him a pointy hat"),
    ("draw a girl who writes a letter", "a girl who writes a letter"),
    ("draw a knight and his dragon, then a castle", "a knight and his dragon, then a castle"),
    ("make a picture of a finder of lost treasures", "a finder of lost treasures"),
    ("draw a list of cartoon animals", "a list of cartoon animals"),
])
def test_ordinary_drawings_with_and_are_still_drawn(text, expected):
    assert find_picture_request(text) == expected


@pytest.mark.parametrize("text, expected", [
    # The kind of picture asked for stays in the idea.
    ("design a logo for my club", "a logo for my club"),
    ("draw the logo of my school", "the logo of my school"),
    ("make me a funny cartoon of a cat please", "a funny cartoon of a cat"),
    ("make an awesome poster about the ocean", "an awesome poster about the ocean"),
    ("Make a school logo for my robotics club", "a school logo for my robotics club"),
    ("draw a portrait of a king", "a portrait of a king"),
    ("make a wallpaper with a dragon", "a wallpaper with a dragon"),
    ("create a painting of a sunset", "a painting of a sunset"),
    ("make posters about space", "posters about space"),
    # Plain picture words say nothing extra, so they are still left out.
    ("create an image of the water cycle", "the water cycle"),
    ("Create a nice drawing of a lion", "a lion"),
    ("make an illustration of a frog", "a frog"),
    ("take a photo of a bird", None),
    ("make a photo of a bird", "a bird"),
])
def test_the_kind_of_picture_asked_for_is_kept(text, expected):
    assert find_picture_request(text) == expected


def test_a_poster_that_also_asks_for_an_answer_goes_to_the_normal_chat():
    assert find_picture_request("make a poster for my cat and tell me its name") is None


def test_long_descriptions_are_cut():
    found = find_picture_request("draw a " + "very " * 200 + "big cat")
    assert found is None or len(found) <= 400


# ---------- the key ----------

def test_is_configured_needs_a_real_looking_account_id_and_a_token():
    assert is_configured(ACCOUNT, TOKEN)
    assert not is_configured(None, TOKEN)
    assert not is_configured(ACCOUNT, "")
    assert not is_configured(ACCOUNT, None)
    assert not is_configured("../../evil", TOKEN)     # no path tricks in the URL
    assert not is_configured("short", TOKEN)


# ---------- the happy path ----------

def test_a_suitable_idea_makes_a_checked_picture():
    result, post, request_check, picture_check = make()
    assert result.status == "ok" and result.generated
    assert result.picture.data[:2] == b"\xff\xd8"          # a plain JPEG
    request_check.assert_called_once()
    picture_check.assert_called_once()
    # Groq is asked first, to save Gemini's tight free quota
    assert picture_check.call_args.kwargs["groq_first"] is True

    url = post.call_args.args[0]
    assert url.startswith("https://api.cloudflare.com/client/v4/accounts/" + ACCOUNT)
    assert url.endswith("flux-1-schnell")
    assert post.call_args.kwargs["headers"]["Authorization"] == f"Bearer {TOKEN}"
    sent = post.call_args.kwargs["json"]
    assert "family-friendly" in sent["prompt"] and "a friendly dragon" in sent["prompt"]
    assert 1 <= sent["steps"] <= 8
    assert post.call_args.kwargs["timeout"]


# ---------- safety: nothing is made or shown unless every check says OK ----------

def test_an_unsuitable_idea_is_refused_before_anything_is_generated():
    result, post, _, picture_check = make(request_verdict="unsuitable")
    assert result.status == "unsuitable"
    assert result.message == REFUSAL_UNSUITABLE_REQUEST
    assert not result.generated and result.picture is None
    post.assert_not_called()
    picture_check.assert_not_called()


def test_an_idea_that_could_not_be_checked_is_not_generated():
    result, post, *_ = make(request_verdict="unchecked")
    assert result.status == "unchecked" and result.message == REFUSAL_UNCHECKED
    post.assert_not_called()


def test_a_crashing_idea_check_fails_closed():
    with patch("picture_maker.check_picture_request_age_appropriate",
               side_effect=RuntimeError("boom")), \
         patch("picture_maker.requests.post") as post:
        result = create_picture(MagicMock(), None, "a cat", ACCOUNT, TOKEN)
    assert result.status == "unchecked"
    post.assert_not_called()


def test_an_unsuitable_finished_picture_is_never_returned():
    result, *_ = make(picture_verdict="unsuitable")
    assert result.status == "unsuitable"
    assert result.message == REFUSAL_UNSUITABLE_RESULT
    assert result.picture is None and result.generated


def test_a_finished_picture_that_could_not_be_checked_is_never_returned():
    result, *_ = make(picture_verdict="unchecked")
    assert result.status == "unchecked" and result.picture is None


def test_a_crashing_picture_check_fails_closed():
    with patch("picture_maker.check_picture_request_age_appropriate", return_value="ok"), \
         patch("picture_maker.check_picture_age_appropriate",
               side_effect=RuntimeError("boom")), \
         patch("picture_maker.requests.post", return_value=good_response()):
        result = create_picture(MagicMock(), None, "a cat", ACCOUNT, TOKEN)
    assert result.status == "unchecked" and result.picture is None


# ---------- no key / errors: friendly, never a crash ----------

def test_without_a_key_nothing_happens():
    result, post, request_check, _ = make(account=None, token=None)
    assert result.status == "no_key" and result.message == OFF_MESSAGE
    post.assert_not_called()
    request_check.assert_not_called()


def test_an_empty_description_asks_for_one():
    result, post, *_ = make("   ")
    assert result.status == "empty" and result.message == EMPTY_MESSAGE
    post.assert_not_called()


def test_http_429_says_busy():
    result, *_ = make(post=MagicMock(return_value=error_response(429)))
    assert result.status == "busy" and result.message == BUSY_MESSAGE


def test_daily_allowance_used_up_says_busy():
    result, *_ = make(post=MagicMock(return_value=error_response(400, [4006])))
    assert result.status == "busy"


@pytest.mark.parametrize("status", [401, 403, 500, 503])
def test_other_errors_give_a_friendly_failure(status):
    result, *_ = make(post=MagicMock(return_value=error_response(status)))
    assert result.status == "failed" and result.message == FAILED_MESSAGE


def test_network_errors_give_a_friendly_failure_and_do_not_leak_the_key(caplog):
    post = MagicMock(side_effect=requests.ConnectionError(f"failed for {TOKEN}"))
    with caplog.at_level("DEBUG"):
        result, *_ = make(post=post)
    assert result.status == "failed"
    assert TOKEN not in caplog.text and TOKEN not in result.message


def test_a_reply_without_a_picture_fails_politely():
    response = good_response()
    response.json.return_value = {"success": True, "result": {}}
    result, *_ = make(post=MagicMock(return_value=response))
    assert result.status == "failed"


def test_a_reply_that_is_not_json_fails_politely():
    response = MagicMock(status_code=200)
    response.json.side_effect = ValueError("not json")
    result, *_ = make(post=MagicMock(return_value=response))
    assert result.status == "failed"


def test_garbage_instead_of_a_picture_fails_politely_and_is_not_checked():
    response = good_response(raw=b"this is not an image")
    result, _, _, picture_check = make(post=MagicMock(return_value=response))
    assert result.status == "failed" and result.picture is None
    picture_check.assert_not_called()


def test_unexpected_errors_never_escape():
    result, *_ = make(post=MagicMock(side_effect=RuntimeError("surprise")))
    assert result.status == "failed"
