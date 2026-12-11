"""Tests for vision_analysis.py (no real Gemini or Groq calls)."""

import io
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

import vision_analysis as va
from gemini_client import BUSY_MESSAGE, DAILY_MESSAGE, GeminiBusy, GeminiUnavailable
from safety import OK, UNCHECKED, UNSUITABLE
from tests.test_app_fallback import fake_chunk


def make_image(fmt="PNG", size=(40, 30), mode="RGB", color="red"):
    buffer = io.BytesIO()
    Image.new(mode, size, color).save(buffer, format=fmt)
    return buffer.getvalue()


def a_picture():
    return va.prepare_picture("cat.png", make_image())


def state():
    return a_picture().as_state()


# ---------- the file ----------

@pytest.mark.parametrize("name,fmt", [("a.png", "PNG"), ("a.jpg", "JPEG"),
                                       ("a.jpeg", "JPEG"), ("a.webp", "WEBP")])
def test_accepts_png_jpg_webp(name, fmt):
    picture = va.prepare_picture(name, make_image(fmt))
    assert picture.mime == "image/jpeg"
    assert Image.open(io.BytesIO(picture.data)).format == "JPEG"
    assert (picture.width, picture.height) == (40, 30)


def test_transparent_png_gets_a_white_background():
    data = make_image("PNG", mode="RGBA", color=(0, 0, 0, 0))
    picture = va.prepare_picture("t.png", data)
    pixel = Image.open(io.BytesIO(picture.data)).getpixel((5, 5))
    assert min(pixel) > 240


def test_big_pictures_are_shrunk():
    picture = va.prepare_picture("big.png", make_image(size=(3200, 1600)))
    assert max(picture.width, picture.height) == va.MAX_SIDE


@pytest.mark.parametrize("name", ["notes.pdf", "movie.gif", "noextension", "x.svg", ""])
def test_rejects_other_file_types(name):
    with pytest.raises(va.PictureError):
        va.prepare_picture(name, make_image())


def test_rejects_fake_pictures_empty_and_huge_files():
    with pytest.raises(va.PictureError):
        va.prepare_picture("fake.png", b"this is not a picture")
    with pytest.raises(va.PictureError):
        va.prepare_picture("empty.png", b"")
    with pytest.raises(va.PictureError):
        va.prepare_picture("huge.png", b"x" * (va.MAX_UPLOAD_BYTES + 1))


def test_a_gif_renamed_to_png_is_rejected():
    with pytest.raises(va.PictureError):
        va.prepare_picture("sneaky.png", make_image("GIF"))


def test_too_many_pixels_rejected():
    with patch.object(va, "MAX_PIXELS", 100):
        with pytest.raises(va.PictureError):
            va.prepare_picture("a.png", make_image(size=(50, 50)))


def test_same_picture_has_same_id():
    assert a_picture().id == a_picture().id


# ---------- the age check ----------

def groq_replying(*replies):
    client = MagicMock()
    client.chat.completions.create.side_effect = [
        MagicMock(choices=[MagicMock(message=MagicMock(content=r))]) for r in replies]
    return client


def test_check_uses_gemini_and_not_groq_when_it_answers():
    groq = MagicMock()
    with patch.object(va, "stream_gemini", return_value=iter(["SAFE"])) as stream:
        assert va.check_picture_age_appropriate(MagicMock(), groq, a_picture()) == OK
    stream.assert_called_once()
    groq.chat.completions.create.assert_not_called()


def test_check_unsafe_from_gemini_is_unsuitable():
    with patch.object(va, "stream_gemini", return_value=iter(["UN", "SAFE"])):
        assert va.check_picture_age_appropriate(
            MagicMock(), MagicMock(), a_picture()) == UNSUITABLE


@pytest.mark.parametrize("error", [GeminiBusy(), GeminiUnavailable("x"), RuntimeError("boom")])
def test_check_falls_back_to_groq_when_gemini_fails(error):
    groq = groq_replying("SAFE")
    with patch.object(va, "stream_gemini", side_effect=error):
        assert va.check_picture_age_appropriate(MagicMock(), groq, a_picture()) == OK
    sent = groq.chat.completions.create.call_args.kwargs["messages"][-1]["content"]
    assert sent[1]["type"] == "image_url"
    assert sent[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_check_without_gemini_key_uses_groq():
    assert va.check_picture_age_appropriate(None, groq_replying("UNSAFE"),
                                            a_picture()) == UNSUITABLE


def test_groq_first_saves_gemini_and_uses_it_only_as_backup():
    gemini = MagicMock()
    with patch.object(va, "stream_gemini") as stream:
        assert va.check_picture_age_appropriate(
            gemini, groq_replying("SAFE"), a_picture(), groq_first=True) == OK
    stream.assert_not_called()

    broken = MagicMock()
    broken.chat.completions.create.side_effect = RuntimeError("down")
    with patch.object(va, "stream_gemini", return_value=iter(["UNSAFE"])):
        assert va.check_picture_age_appropriate(
            gemini, broken, a_picture(), groq_first=True) == UNSUITABLE
    assert va.check_picture_age_appropriate(
        None, broken, a_picture(), groq_first=True) == UNCHECKED


def test_prepare_picture_can_make_a_smaller_picture():
    picture = va.prepare_picture("a.png", make_image(size=(2000, 1000)), max_side=800)
    assert max(picture.width, picture.height) <= 800


def test_check_fails_closed():
    broken = MagicMock()
    broken.chat.completions.create.side_effect = RuntimeError("down")
    assert va.check_picture_age_appropriate(None, broken, a_picture()) == UNCHECKED
    # confusing answers never count as safe
    assert va.check_picture_age_appropriate(
        None, groq_replying("maybe", "maybe", "maybe", "maybe"), a_picture()) == UNCHECKED
    with patch.object(va, "stream_gemini", return_value=iter(["I think so"])):
        assert va.check_picture_age_appropriate(
            MagicMock(), broken, a_picture()) == UNCHECKED


def test_check_retries_bigger_when_groq_reply_is_empty():
    groq = groq_replying("", "SAFE")
    assert va.check_picture_age_appropriate(None, groq, a_picture()) == OK
    tokens = [c.kwargs["max_tokens"] for c in groq.chat.completions.create.call_args_list]
    assert tokens[0] < tokens[1]


# ---------- the answer ----------

def groq_streaming(answer):
    client = MagicMock()
    client.chat.completions.create.side_effect = (
        lambda **kw: iter([fake_chunk(answer)]))
    return client


def text_of(pieces):
    return "".join(pieces)


def test_answer_from_gemini_sends_picture_with_question_and_history():
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}]
    groq = MagicMock()
    with patch.object(va, "stream_gemini", return_value=iter(["A cat."])) as stream:
        out = text_of(va.stream_picture_answer(state(), "What animal?", history,
                                               MagicMock(), groq))
    assert out == "A cat."
    contents = stream.call_args.args[1]
    assert [c["role"] for c in contents] == ["user", "model", "user"]
    last_parts = contents[-1]["parts"]
    assert last_parts[0].inline_data.mime_type == "image/jpeg"
    assert last_parts[1] == {"text": "What animal?"}
    assert stream.call_args.args[2] == va.VISION_INSTRUCTIONS
    groq.chat.completions.create.assert_not_called()


def test_blank_question_gets_a_default():
    with patch.object(va, "stream_gemini", return_value=iter(["ok"])) as stream:
        text_of(va.stream_picture_answer(state(), "  ", [], MagicMock(), MagicMock()))
    assert stream.call_args.args[1][-1]["parts"][1]["text"] == va.DEFAULT_QUESTION


def test_no_gemini_key_uses_groq_vision_without_a_note():
    groq = groq_streaming("It is a cat.")
    out = text_of(va.stream_picture_answer(state(), "What?", [], None, groq))
    assert out == "It is a cat."
    kwargs = groq.chat.completions.create.call_args.kwargs
    assert kwargs["model"] == va.GROQ_VISION_MODELS[0]
    assert kwargs["messages"][-1]["content"][1]["type"] == "image_url"


@pytest.mark.parametrize("error", [GeminiUnavailable("x"), RuntimeError("boom")])
def test_gemini_failure_falls_back_to_groq_with_a_note(error):
    groq = groq_streaming("Backup answer.")
    with patch.object(va, "stream_gemini", side_effect=error):
        out = text_of(va.stream_picture_answer(state(), "What?", [], MagicMock(), groq))
    assert out.startswith("Backup answer.")
    assert va.FALLBACK_NOTE in out


def test_gemini_busy_falls_back_to_groq():
    groq = groq_streaming("Backup answer.")
    with patch.object(va, "stream_gemini", side_effect=GeminiBusy()):
        out = text_of(va.stream_picture_answer(state(), "What?", [], MagicMock(), groq))
    assert "Backup answer." in out


def test_busy_message_when_gemini_busy_and_groq_fails_too():
    groq = MagicMock()
    groq.chat.completions.create.side_effect = RuntimeError("down")
    with patch.object(va, "stream_gemini", side_effect=GeminiBusy()):
        out = text_of(va.stream_picture_answer(state(), "What?", [], MagicMock(), groq))
    assert out == BUSY_MESSAGE


def test_daily_limit_message_when_gemini_is_used_up_and_groq_fails_too():
    groq = MagicMock()
    groq.chat.completions.create.side_effect = RuntimeError("down")
    with patch.object(va, "stream_gemini", side_effect=GeminiBusy(daily=True)):
        out = text_of(va.stream_picture_answer(state(), "What?", [], MagicMock(), groq))
    assert out == DAILY_MESSAGE


def test_friendly_message_when_everything_fails_and_never_raises():
    groq = MagicMock()
    groq.chat.completions.create.side_effect = RuntimeError("down")
    out = text_of(va.stream_picture_answer(state(), "What?", [], None, groq))
    assert out == va.FAILED_MESSAGE


def test_second_groq_vision_model_is_tried_if_the_first_is_missing(monkeypatch):
    # (Today only one Groq vision model is listed, so give the code two.)
    monkeypatch.setattr(va, "GROQ_VISION_MODELS", ["model-one", "model-two"])
    groq = MagicMock()
    calls = []

    def create(**kwargs):
        calls.append(kwargs["model"])
        if len(calls) == 1:
            raise RuntimeError("model not found")
        return iter([fake_chunk("From model two.")])

    groq.chat.completions.create.side_effect = create
    out = text_of(va.stream_picture_answer(state(), "What?", [], None, groq))
    assert out == "From model two."
    assert calls == ["model-one", "model-two"]


def test_no_shut_down_groq_model_is_in_the_vision_list():
    # Groq shut meta-llama/llama-4-scout-17b-16e-instruct down on 2026-07-17;
    # keeping it only wasted one failed request before every fallback.
    from ai_config import GROQ_VISION_MODELS, RETIRED_GROQ_MODELS
    assert GROQ_VISION_MODELS, "the Groq picture fallback needs at least one model"
    assert not set(GROQ_VISION_MODELS) & RETIRED_GROQ_MODELS
    assert va.GROQ_VISION_MODELS == GROQ_VISION_MODELS
    import chat_logic, safety
    assert chat_logic.CHAT_MODEL not in RETIRED_GROQ_MODELS
    assert safety.CLASSIFIER_MODEL not in RETIRED_GROQ_MODELS
