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
    ("can you generate a cartoon of a robot teacher", "a robot teacher"),
    ("show me a picture of the solar system", "the solar system"),
    ("make a poster about recycling", "recycling"),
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
