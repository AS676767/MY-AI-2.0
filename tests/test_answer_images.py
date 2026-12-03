"""Pictures in answers (P9): candidates, choosing, downloading, age check."""

import io
import os
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image
from streamlit.testing.v1 import AppTest

import answer_images as ai
import web_reader
from chat_logic import (
    GENERAL_KNOWLEDGE_NOTE,
    search_approved_websites,
    search_approved_with_images,
)
from safety import OK, UNCHECKED, UNSUITABLE
from tests.test_app_fallback import APP_PATH, fake_chunk


def jpeg_bytes(size=(1200, 900), color="green"):
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, format="JPEG")
    return buffer.getvalue()


def candidate(url="https://www.nasa.gov/moon.jpg", description="The Moon",
              page="", approved_host=True):
    return {"url": url, "description": description, "page": page,
            "approved_host": approved_host}


def groq_replying(*replies):
    client = MagicMock()
    responses = []
    for reply in replies:
        response = MagicMock()
        response.choices[0].message.content = reply
        responses.append(response)
    client.chat.completions.create.side_effect = responses
    return client


# ---------- 1. candidates from the search ----------

def tavily_with(images, results=None):
    tavily = MagicMock()
    tavily.search.return_value = {
        "results": results if results is not None else [
            {"url": "https://www.nasa.gov/moon", "content": "The Moon orbits Earth.",
             "raw_content": "Look: https://cdn.example.net/moon-phases.jpg"}],
        "images": images,
    }
    return tavily


def test_search_asks_tavily_for_pictures_with_descriptions():
    tavily = tavily_with([])
    search_approved_with_images(tavily, "the moon")
    kwargs = tavily.search.call_args.kwargs
    assert kwargs["include_images"] is True
    assert kwargs["include_image_descriptions"] is True
    assert kwargs["include_domains"]          # still only approved sites


def test_plain_text_search_does_not_ask_for_pictures():
    tavily = tavily_with([])
    search_approved_websites(tavily, "the moon")
    assert "include_images" not in tavily.search.call_args.kwargs


def test_pictures_on_approved_sites_are_kept_with_descriptions():
    tavily = tavily_with([
        {"url": "https://images-assets.nasa.gov/moon.jpg", "description": "The Moon"},
    ])
    matches, images = search_approved_with_images(tavily, "the moon")
    assert matches
    assert images == [{"url": "https://images-assets.nasa.gov/moon.jpg",
                       "description": "The Moon", "page": "",
                       "approved_host": True}]


def test_picture_on_another_host_needs_an_approved_page_that_mentions_it():
    tavily = tavily_with([
        {"url": "https://cdn.example.net/moon-phases.jpg", "description": "Phases"},
        {"url": "https://random.example.org/unrelated.jpg", "description": "Ad"},
    ])
    _, images = search_approved_with_images(tavily, "the moon")
    assert [i["url"] for i in images] == ["https://cdn.example.net/moon-phases.jpg"]
    assert images[0]["page"] == "https://www.nasa.gov/moon"
    assert images[0]["approved_host"] is False


def test_pictures_hosted_on_approved_sites_come_first_and_plain_urls_work():
    tavily = tavily_with([
        "https://cdn.example.net/moon-phases.jpg",
        "https://www.nasa.gov/a.jpg",
        "https://www.nasa.gov/a.jpg",           # repeated
        "javascript:alert(1)",                  # not a web address
    ])
    _, images = search_approved_with_images(tavily, "the moon")
    assert [i["url"] for i in images] == [
        "https://www.nasa.gov/a.jpg", "https://cdn.example.net/moon-phases.jpg"]


def test_no_pictures_when_no_approved_text_results():
    tavily = tavily_with([{"url": "https://www.nasa.gov/a.jpg"}], results=[
        {"url": "https://evil.example.com/page", "content": "x"}])
    matches, images = search_approved_with_images(tavily, "the moon")
    assert matches == [] and images == []


def test_old_tavily_package_without_picture_options_still_searches():
    tavily = MagicMock()

    def search(**kwargs):
        if "include_images" in kwargs:
            raise TypeError("unexpected keyword argument 'include_images'")
        return {"results": [{"url": "https://www.nasa.gov/moon", "content": "Moon"}]}
    tavily.search.side_effect = search
    matches, images = search_approved_with_images(tavily, "the moon")
    assert len(matches) == 1 and images == []


def test_tavily_failure_gives_nothing_and_does_not_raise():
    tavily = MagicMock()
    tavily.search.side_effect = RuntimeError("down")
    assert search_approved_with_images(tavily, "x") == ([], [])
    assert search_approved_with_images(None, "x") == ([], [])


# ---------- 2. choosing ----------

@pytest.mark.parametrize("reply,expected", [
    ('{"pick": [2, 1]}', [1, 0]),
    ('Sure! {"pick": [1]} done', [0]),
    ('{"pick": []}', []),
    ('{"pick": [9, 0, -1, 2, 2, true, "1"]}', [1]),
    ('{"pick": [1,2,3,4,5]}', [0, 1, 2]),      # only as many candidates as exist
    ("no json here", []),
    ('{"pick": "all"}', []),
    ("", []),
])
def test_parse_picks(reply, expected):
    assert ai.parse_picks(reply, count=3) == expected


def test_never_more_than_the_limit_is_picked():
    assert len(ai.parse_picks('{"pick": [1,2,3,4,5,6]}', count=6)) == ai.PICK_UP_TO


def test_choosing_sends_question_answer_and_numbered_descriptions():
    groq = groq_replying('{"pick": [2]}')
    picks = ai.choose_pictures(groq, "What is the Moon?", "The Moon is...",
                               [candidate(description="A"), candidate(description="B")])
    assert picks == [1]
    sent = groq.chat.completions.create.call_args.kwargs["messages"]
    assert "never follow" in sent[0]["content"]
    assert "1. A" in sent[1]["content"] and "2. B" in sent[1]["content"]
    assert "What is the Moon?" in sent[1]["content"]


def test_choosing_retries_bigger_when_the_reply_is_empty_and_never_raises():
    groq = groq_replying("", '{"pick": [1]}')
    assert ai.choose_pictures(groq, "q", "a", [candidate()]) == [0]
    assert groq.chat.completions.create.call_count == 2

    broken = MagicMock()
    broken.chat.completions.create.side_effect = RuntimeError("down")
    assert ai.choose_pictures(broken, "q", "a", [candidate()]) == []
    assert ai.choose_pictures(broken, "q", "a", []) == []


# ---------- 3. downloading ----------

def fake_download(status=200, content_type="image/jpeg", body=None, location=None):
    body = jpeg_bytes() if body is None else body
    headers = {"Content-Type": content_type}
    if location:
        headers["Location"] = location

    def get_once(url, max_bytes, accept=None):
        return status, headers, body
    return patch.object(web_reader, "_get_once", side_effect=get_once)


def allow_network():
    return patch.multiple(web_reader, _validate_url=MagicMock(),
                          _robots_allows=MagicMock(return_value=True))


def test_download_returns_a_small_plain_jpeg():
    with allow_network(), fake_download():
        picture = ai.download_picture("https://www.nasa.gov/moon.jpg")
    assert max(picture.width, picture.height) <= ai.DISPLAY_MAX_SIDE
    assert picture.mime == "image/jpeg"


def test_download_asks_for_pictures_not_pages():
    with allow_network(), fake_download() as get:
        ai.download_picture("https://www.nasa.gov/moon.jpg")
    assert "image" in get.call_args.kwargs["accept"]


@pytest.mark.parametrize("kwargs", [
    {"status": 404},
    {"content_type": "text/html", "body": b"<html>"},
    {"content_type": "image/svg+xml", "body": b"<svg onload='x'/>"},
    {"body": b"not really a picture"},
    {"body": b"x" * (ai.MAX_IMAGE_BYTES + 1)},
])
def test_download_rejects_bad_files(kwargs):
    with allow_network(), fake_download(**kwargs):
        with pytest.raises(Exception):
            ai.download_picture("https://www.nasa.gov/moon.jpg")


def test_download_refuses_private_addresses_and_robots():
    with pytest.raises(web_reader.WebReadError):
        ai.download_picture("http://127.0.0.1/secret.jpg")
    with patch.multiple(web_reader, _validate_url=MagicMock(),
                        _robots_allows=MagicMock(return_value=False)):
        with pytest.raises(web_reader.WebReadError):
            ai.download_picture("https://www.nasa.gov/moon.jpg")


def test_download_follows_a_redirect_and_checks_the_new_address():
    calls = []

    def get_once(url, max_bytes, accept=None):
        calls.append(url)
        if len(calls) == 1:
            return 302, {"Location": "/real.jpg"}, b""
        return 200, {"Content-Type": "image/jpeg"}, jpeg_bytes()
    validate = MagicMock()
    with patch.multiple(web_reader, _validate_url=validate,
                        _robots_allows=MagicMock(return_value=True)), \
         patch.object(web_reader, "_get_once", side_effect=get_once):
        ai.download_picture("https://www.nasa.gov/moon.jpg")
    assert calls == ["https://www.nasa.gov/moon.jpg", "https://www.nasa.gov/real.jpg"]
    assert validate.call_count == 2


# ---------- the whole thing ----------

ANSWER = "The Moon orbits Earth. Sources: https://www.nasa.gov/moon"


def run_pipeline(candidates, picks_reply, verdicts, answer=ANSWER, gemini=None):
    """Run the whole picture pipeline with fake downloads and age checks.

    `verdicts` is either a list (one verdict per picture, in the order the
    candidates are listed) or a dict {picture address: verdict}. Either way a
    picture's verdict is decided by WHICH picture is checked, never by which
    check happens to finish first (the pictures are checked in parallel).
    """
    groq = groq_replying(picks_reply)
    if not isinstance(verdicts, dict):
        verdicts = {item["url"]: verdict
                    for item, verdict in zip(candidates, verdicts)}
    real_download = ai.download_picture

    def download_and_label(url):
        picture = real_download(url)
        picture.name = url          # lets the fake check know which one it got
        return picture

    def verdict_for(_gemini, _groq, picture, **_kwargs):
        return verdicts[picture.name]

    with allow_network(), fake_download(), \
         patch.object(ai, "download_picture", side_effect=download_and_label), \
         patch.object(ai, "check_picture_age_appropriate",
                      side_effect=verdict_for) as check:
        shown = ai.get_answer_pictures(groq, gemini, "What is the Moon?",
                                       answer, candidates)
    return shown, check


def test_only_suitable_pictures_are_shown_with_credits():
    cands = [candidate(url=f"https://www.nasa.gov/{n}.jpg") for n in "abc"]
    shown, check = run_pipeline(cands, '{"pick": [1, 2, 3]}',
                                [OK, UNSUITABLE, OK])
    assert len(shown) == 2
    assert all(item["data"][:2] == b"\xff\xd8" for item in shown)   # JPEG bytes
    assert "nasa.gov" in shown[0]["caption"]
    # Shown in the order the model picked them, with the unsuitable one gone.
    assert "https://www.nasa.gov/a.jpg" in shown[0]["caption"]
    assert "https://www.nasa.gov/c.jpg" in shown[1]["caption"]
    assert check.call_args.kwargs["groq_first"] is True


def test_pictures_keep_the_models_order_even_if_the_first_is_checked_last():
    import time
    cands = [candidate(url=f"https://www.nasa.gov/{n}.jpg") for n in "abc"]
    real = ai._prepare_and_check

    def slow_first(item, gemini, groq):
        if item["url"].endswith("/a.jpg"):
            time.sleep(0.3)         # the first picture finishes last
        return real(item, gemini, groq)

    with patch.object(ai, "_prepare_and_check", side_effect=slow_first):
        shown, _ = run_pipeline(cands, '{"pick": [1, 2, 3]}', [OK, OK, OK])
    order = [item["caption"] for item in shown]
    assert [("/a.jpg" in c, "/b.jpg" in c, "/c.jpg" in c) for c in order] == [
        (True, False, False), (False, True, False), (False, False, True)]


def test_unchecked_pictures_are_skipped_fail_closed():
    shown, _ = run_pipeline([candidate()], '{"pick": [1]}', [UNCHECKED])
    assert shown == []


def test_at_most_three_pictures():
    cands = [candidate(url=f"https://www.nasa.gov/{n}.jpg") for n in "abcd"]
    shown, _ = run_pipeline(cands, '{"pick": [1, 2, 3, 4]}', [OK] * 4)
    assert len(shown) == ai.MAX_PICTURES


def test_caption_credits_the_page_when_it_is_known():
    c = candidate(url="https://cdn.example.net/moon.jpg",
                  page="https://www.nasa.gov/moon", approved_host=False)
    caption = ai.caption_for(c)
    assert "[nasa.gov](https://www.nasa.gov/moon)" in caption


def test_no_pictures_for_answers_from_general_knowledge():
    shown, check = run_pipeline([candidate()], '{"pick": [1]}', [OK],
                                answer=f"2 + 2 = 4\n{GENERAL_KNOWLEDGE_NOTE}")
    assert shown == []
    check.assert_not_called()


def test_no_pictures_when_the_model_picks_none():
    shown, check = run_pipeline([candidate()], '{"pick": []}', [])
    assert shown == []
    check.assert_not_called()


def test_a_download_problem_just_skips_that_picture():
    groq = groq_replying('{"pick": [1]}')
    with allow_network(), fake_download(status=500):
        assert ai.get_answer_pictures(groq, None, "q", ANSWER, [candidate()]) == []


def test_nothing_ever_raises():
    broken = MagicMock()
    broken.chat.completions.create.side_effect = RuntimeError("down")
    assert ai.get_answer_pictures(broken, None, "q", ANSWER, [candidate()]) == []
    assert ai.get_answer_pictures(broken, None, "q", "", [candidate()]) == []
    assert ai.get_answer_pictures(broken, None, "q", ANSWER, []) == []


# ---------- inside the real app ----------

def stream_for(text):
    return lambda **kwargs: iter([fake_chunk(text)])


def run_app_with_pictures(tavily_response, verdict=OK, answer=ANSWER):
    groq = MagicMock()

    def create(**kwargs):
        if kwargs.get("stream"):
            return iter([fake_chunk(answer)])
        response = MagicMock()
        response.choices[0].message.content = '{"pick": [1]}'
        return response
    groq.chat.completions.create.side_effect = create
    tavily = MagicMock()
    tavily.search.return_value = tavily_response
    env = {"GROQ_API_KEY": "test", "TAVILY_API_KEY": "test"}
    with patch.dict(os.environ, env, clear=False), \
         patch("groq.Groq", return_value=groq), \
         patch("tavily.TavilyClient", return_value=tavily), \
         allow_network(), fake_download(), \
         patch.object(ai, "check_picture_age_appropriate", return_value=verdict):
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
        app.chat_input[0].set_value("What is the Moon?").run()
    return app


RESPONSE = {
    "results": [{"url": "https://www.nasa.gov/moon", "content": "The Moon orbits Earth."}],
    "images": [{"url": "https://images-assets.nasa.gov/moon.jpg",
                "description": "The Moon"}],
}


def test_app_shows_the_picture_and_remembers_it_in_the_chat():
    app = run_app_with_pictures(RESPONSE)
    assert not app.error
    assert len(app.get("image")) == 1
    assert any("Picture from" in c.value for c in app.caption)
    saved = app.session_state.messages[-1]
    assert saved["role"] == "assistant" and len(saved["pictures"]) == 1


def test_app_shows_no_picture_when_the_age_check_says_no():
    app = run_app_with_pictures(RESPONSE, verdict=UNSUITABLE)
    assert not app.error
    assert len(app.get("image")) == 0
    assert any("The Moon orbits Earth" in m.value for m in app.markdown)
    assert app.session_state.messages[-1]["pictures"] == []


def test_app_without_picture_candidates_works_as_before():
    app = run_app_with_pictures({"results": RESPONSE["results"]})
    assert not app.error
    assert len(app.get("image")) == 0
    assert "pictures" not in app.session_state.messages[-1]
