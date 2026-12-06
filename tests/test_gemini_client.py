from unittest.mock import MagicMock, patch

import pytest
from google.genai import errors

import gemini_client
from gemini_client import (
    GeminiBusy,
    GeminiUnavailable,
    make_client,
    stream_gemini,
)


def chunk(text):
    c = MagicMock()
    c.text = text
    return c


def api_error(code, status="ERROR"):
    return errors.APIError(code, {"error": {"code": code, "status": status,
                                            "message": "x"}})


def client_with(*behaviours):
    """Each behaviour is a list of chunks, or an Exception raised on the call."""
    client = MagicMock()
    queue = list(behaviours)

    def generate(model, contents, config):
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return iter(item)

    client.models.generate_content_stream.side_effect = generate
    return client


def collect(gen):
    return "".join(gen)


def test_streams_text_from_the_first_model():
    client = client_with([chunk("Hel"), chunk("lo")])
    assert collect(stream_gemini(client, "q", "sys")) == "Hello"
    first = client.models.generate_content_stream.call_args.kwargs
    assert first["model"] == "gemini-3.5-flash"


def test_safety_filters_are_on():
    client = client_with([chunk("ok")])
    collect(stream_gemini(client, "q", "sys"))
    config = client.models.generate_content_stream.call_args.kwargs["config"]
    assert len(config.safety_settings) == 4
    assert all("MEDIUM" in str(s.threshold) for s in config.safety_settings)


def test_quota_error_tries_the_next_model():
    client = client_with(api_error(429, "RESOURCE_EXHAUSTED"), [chunk("ok")])
    assert collect(stream_gemini(client, "q", "sys")) == "ok"
    models = [c.kwargs["model"]
              for c in client.models.generate_content_stream.call_args_list]
    assert models[0] != models[1]


def test_all_models_over_quota_is_busy():
    err = api_error(429, "RESOURCE_EXHAUSTED")
    client = client_with(err, err, err)
    with pytest.raises(GeminiBusy):
        collect(stream_gemini(client, "q", "sys"))


def test_missing_model_moves_on_then_answers():
    client = client_with(api_error(404, "NOT_FOUND"), [chunk("fine")])
    assert collect(stream_gemini(client, "q", "sys")) == "fine"


def test_bad_key_stops_straight_away():
    client = client_with(api_error(403, "PERMISSION_DENIED"))
    with pytest.raises(GeminiUnavailable):
        collect(stream_gemini(client, "q", "sys"))
    assert client.models.generate_content_stream.call_count == 1


def test_empty_replies_everywhere_is_unavailable():
    client = client_with([chunk("")], [chunk(None)], [])
    with pytest.raises(GeminiUnavailable):
        collect(stream_gemini(client, "q", "sys"))


def test_stream_breaking_half_way_is_reported():
    def broken():
        yield chunk("Part one. ")
        raise RuntimeError("connection lost")
    client = client_with(broken())
    gen = stream_gemini(client, "q", "sys")
    assert next(gen) == "Part one. "
    with pytest.raises(GeminiUnavailable):
        next(gen)


def test_no_key_means_no_client():
    assert make_client("") is None
    assert make_client(None) is None


def test_client_is_made_when_there_is_a_key():
    assert make_client("fake-key-for-test") is not None


def test_models_come_from_the_one_config_spot():
    import ai_config
    assert gemini_client.GEMINI_MODELS is ai_config.GEMINI_MODELS


def test_a_number_that_merely_contains_429_is_not_a_quota_error():
    assert not gemini_client._is_quota_error(
        RuntimeError("request had 14290 tokens"))
    assert not gemini_client._is_quota_error(RuntimeError("id req_429abc"))
    assert gemini_client._is_quota_error(RuntimeError("Error code: 429"))
    assert gemini_client._is_quota_error(api_error(429, "RESOURCE_EXHAUSTED"))
