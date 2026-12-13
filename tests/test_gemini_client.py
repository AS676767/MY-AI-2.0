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
    assert first["model"] == gemini_client.GEMINI_MODELS[0]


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


# ---- pausing a model that is out of free requests ----

def quota_error(quota_id, retry_delay=None):
    details = [{"@type": "type.googleapis.com/google.rpc.QuotaFailure",
                "violations": [{"quotaId": quota_id}]}]
    if retry_delay:
        details.append({"@type": "type.googleapis.com/google.rpc.RetryInfo",
                        "retryDelay": retry_delay})
    return errors.APIError(429, {"error": {
        "code": 429, "status": "RESOURCE_EXHAUSTED",
        "message": "You exceeded your current quota", "details": details}})


DAILY = "GenerateRequestsPerDayPerProjectPerModel-FreeTier"
PER_MINUTE = "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"


def test_a_per_day_limit_is_told_apart_from_a_per_minute_one():
    assert gemini_client._is_daily_quota_error(quota_error(DAILY))
    assert not gemini_client._is_daily_quota_error(quota_error(PER_MINUTE))
    assert not gemini_client._is_daily_quota_error(RuntimeError("429"))


def test_every_model_out_for_the_day_gives_the_daily_message():
    err = quota_error(DAILY)
    client = client_with(err, err, err)
    with pytest.raises(GeminiBusy) as caught:
        collect(stream_gemini(client, "q", "sys"))
    assert caught.value.daily is True
    assert caught.value.message == gemini_client.DAILY_MESSAGE


def test_a_per_minute_limit_keeps_the_try_again_in_a_minute_message():
    err = quota_error(PER_MINUTE)
    client = client_with(err, err, err)
    with pytest.raises(GeminiBusy) as caught:
        collect(stream_gemini(client, "q", "sys"))
    assert caught.value.daily is False
    assert caught.value.message == gemini_client.BUSY_MESSAGE
    assert "minute" in caught.value.message


def test_a_mix_of_daily_and_per_minute_limits_is_not_called_daily():
    client = client_with(quota_error(DAILY), quota_error(PER_MINUTE),
                         quota_error(DAILY))
    with pytest.raises(GeminiBusy) as caught:
        collect(stream_gemini(client, "q", "sys"))
    assert caught.value.daily is False


def test_models_that_ran_out_are_not_asked_again_straight_away():
    err = quota_error(PER_MINUTE)
    n = len(gemini_client.GEMINI_MODELS)
    first = client_with(*[err] * n)
    with pytest.raises(GeminiBusy):
        collect(stream_gemini(first, "q", "sys"))
    assert first.models.generate_content_stream.call_count == n

    second = client_with()           # would fail the test if it were called
    with pytest.raises(GeminiBusy):
        collect(stream_gemini(second, "q", "sys"))
    second.models.generate_content_stream.assert_not_called()


def test_the_daily_message_survives_the_pause():
    first = client_with(*[quota_error(DAILY)] * len(gemini_client.GEMINI_MODELS))
    with pytest.raises(GeminiBusy):
        collect(stream_gemini(first, "q", "sys"))
    with pytest.raises(GeminiBusy) as caught:
        collect(stream_gemini(client_with(), "q", "sys"))
    assert caught.value.daily is True


def test_a_paused_model_is_skipped_but_the_others_still_answer():
    first = client_with(quota_error(PER_MINUTE), [chunk("from model two")])
    assert collect(stream_gemini(first, "q", "sys")) == "from model two"

    second = client_with([chunk("again two")])
    assert collect(stream_gemini(second, "q", "sys")) == "again two"
    asked = [c.kwargs["model"]
             for c in second.models.generate_content_stream.call_args_list]
    assert asked == [gemini_client.GEMINI_MODELS[1]]


def test_a_model_is_asked_again_after_its_pause():
    with patch("gemini_client.time.monotonic", return_value=1000.0):
        client = client_with(quota_error(PER_MINUTE), [chunk("two")])
        collect(stream_gemini(client, "q", "sys"))
    later = 1000.0 + gemini_client.MINUTE_PAUSE_SECONDS + 1
    with patch("gemini_client.time.monotonic", return_value=later):
        again = client_with([chunk("one is back")])
        assert collect(stream_gemini(again, "q", "sys")) == "one is back"
    asked = again.models.generate_content_stream.call_args.kwargs["model"]
    assert asked == gemini_client.GEMINI_MODELS[0]


def test_a_daily_limit_pauses_much_longer_than_a_minute_one():
    assert (gemini_client._pause_seconds(quota_error(DAILY))
            == gemini_client.DAILY_PAUSE_SECONDS)
    assert (gemini_client._pause_seconds(quota_error(PER_MINUTE))
            == gemini_client.MINUTE_PAUSE_SECONDS)
    assert gemini_client.DAILY_PAUSE_SECONDS > 10 * gemini_client.MINUTE_PAUSE_SECONDS


def test_the_wait_google_asks_for_is_used_but_kept_within_limits():
    pause = gemini_client._pause_seconds
    assert pause(quota_error(PER_MINUTE, "54s")) == 54
    assert pause(quota_error(PER_MINUTE, "1.5s")) == gemini_client.MINUTE_PAUSE_MIN_SECONDS
    assert pause(quota_error(PER_MINUTE, "3600s")) == gemini_client.MINUTE_PAUSE_MAX_SECONDS


def test_other_errors_never_pause_a_model():
    client = client_with(api_error(404, "NOT_FOUND"), [chunk("fine")])
    collect(stream_gemini(client, "q", "sys"))
    again = client_with([chunk("first model works")])
    collect(stream_gemini(again, "q", "sys"))
    assert (again.models.generate_content_stream.call_args.kwargs["model"]
            == gemini_client.GEMINI_MODELS[0])


def test_model_list_has_no_retired_or_duplicate_models():
    import ai_config

    models = ai_config.GEMINI_MODELS
    assert models, "at least one Gemini model is needed"
    assert len(models) == len(set(models))
    assert not set(models) & ai_config.RETIRED_GEMINI_MODELS
    assert not set(ai_config.GEMINI_VISION_MODELS) & ai_config.RETIRED_GEMINI_MODELS


def blocked_chunk(reason):
    c = MagicMock()
    c.text = None
    c.prompt_feedback.block_reason = reason
    return c


def test_a_request_blocked_by_google_is_not_sent_to_the_other_models():
    from google.genai import types
    client = client_with([blocked_chunk(types.BlockedReason.SAFETY)],
                         [chunk("never used")])
    with pytest.raises(GeminiUnavailable):
        collect(stream_gemini(client, "q", "sys"))
    assert client.models.generate_content_stream.call_count == 1


def test_an_unspecified_block_reason_is_not_a_block():
    from google.genai import types
    client = client_with([blocked_chunk(types.BlockedReason.BLOCKED_REASON_UNSPECIFIED),
                          chunk("fine")])
    assert collect(stream_gemini(client, "q", "sys")) == "fine"


def test_an_empty_reply_still_tries_the_next_model():
    client = client_with([chunk(None)], [chunk("second")])
    assert collect(stream_gemini(client, "q", "sys")) == "second"
