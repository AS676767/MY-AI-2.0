"""Made-up links are removed from answers; real source links stay."""

import random

from link_guard import (
    allowed_source_urls,
    normalize_url,
    remove_unlisted_links,
    stream_without_made_up_links,
)

REAL = "https://www.nasa.gov/earth/facts"
ALLOWED = {normalize_url(REAL)}


def clean(text):
    return remove_unlisted_links(text, ALLOWED)


def streamed(text, size, allowed=(REAL,)):
    pieces = [text[i:i + size] for i in range(0, len(text), size)]
    return "".join(stream_without_made_up_links(iter(pieces), list(allowed)))


def test_normalize_ignores_scheme_www_slash_query_and_fragment():
    assert normalize_url("http://WWW.NASA.gov/earth/facts/?a=1#top") == \
        normalize_url("https://nasa.gov/earth/facts")
    assert normalize_url("https://nasa.gov/a") != normalize_url("https://nasa.gov/b")
    assert normalize_url("") == ""


def test_real_link_is_kept_in_every_form():
    text = (f"See [NASA]({REAL}) or {REAL}, also <{REAL}>.\n"
            f"Sources:\n- {REAL}\n")
    assert clean(text) == text
    assert clean("Page: http://nasa.gov/earth/facts/.") == \
        "Page: http://nasa.gov/earth/facts/."


def test_made_up_bare_link_is_removed_but_the_words_stay():
    out = clean("Learn more at https://fake-site.com/earth for details.")
    assert "fake-site" not in out
    assert out == "Learn more at for details."


def test_made_up_markdown_link_keeps_its_label():
    out = clean("Read [this great article](https://invented.org/x) today.")
    assert out == "Read this great article today."


def test_link_on_a_wrong_page_of_an_approved_site_is_removed():
    assert "nasa.gov" not in clean("Try https://www.nasa.gov/made/up/page now")


def test_punctuation_after_a_link_is_not_part_of_it():
    assert clean("Good news (see https://fake.com/a).") == "Good news (see)."
    assert clean(f"Real: ({REAL}).") == f"Real: ({REAL})."


def test_emptied_list_items_are_dropped():
    text = f"Sources:\n- https://fake.com/a\n- {REAL}\n- https://fake.org/b\n"
    assert clean(text) == f"Sources:\n- {REAL}\n"


def test_text_without_links_is_untouched():
    text = "Plants make food.\n\n- light\n- water\n"
    assert clean(text) == text


def test_allowed_source_urls_uses_matches_and_page():
    matches = [{"url": "https://a.org/1", "content": "x"}, {"content": "y"}]
    page = {"url": "https://b.org/p"}
    assert allowed_source_urls(matches, page) == ["https://a.org/1",
                                                  "https://b.org/p"]
    assert allowed_source_urls(None, None) == []


SAMPLE = (
    "The Earth is round [Learn why](https://invented.org/round) and "
    f"[NASA page]({REAL}).\n\nMore at https://fake.com/earth, or ask me.\n"
    "- Item one\n- https://fake.com/x\n- Item three\n\n"
    f"Sources:\n- https://fake.com/s\n- {REAL}\n"
)


def test_streaming_gives_the_same_result_however_it_is_split():
    expected = streamed(SAMPLE, len(SAMPLE))
    assert "fake.com" not in expected and "invented.org" not in expected
    assert REAL in expected and "Item three" in expected
    for size in (1, 2, 3, 5, 7, 11, 40):
        assert streamed(SAMPLE, size) == expected, size
    rng = random.Random(7)
    for _ in range(30):
        cuts = sorted(rng.sample(range(1, len(SAMPLE)), 12))
        pieces = [SAMPLE[a:b] for a, b in zip([0] + cuts, cuts + [len(SAMPLE)])]
        got = "".join(stream_without_made_up_links(iter(pieces), [REAL]))
        assert got == expected


def test_sources_heading_is_dropped_when_all_its_links_were_made_up():
    text = "It is round.\n\nSources:\n- https://fake.com/a\n- https://fake.org/b\n"
    for size in (1, 4, 100):
        out = streamed(text, size)
        assert "Sources" not in out and "fake" not in out
        assert out.startswith("It is round.")


def test_a_link_split_between_pieces_is_still_caught():
    pieces = ["Visit https://fa", "ke-site.", "com/x now"]
    out = "".join(stream_without_made_up_links(iter(pieces), []))
    assert "fake" not in out and out == "Visit now"


def test_nothing_is_lost_without_links_and_streaming_starts_early():
    pieces = ["Hello ", "there, ", "friend"]
    out = list(stream_without_made_up_links(iter(pieces), []))
    assert "".join(out) == "Hello there, friend"
    assert out[0] == "Hello"           # released before the answer finished


def test_word_sources_at_the_end_of_a_sentence_is_not_lost():
    out = "".join(stream_without_made_up_links(
        iter(["Check the ", "sources"]), []))
    assert out == "Check the sources"


def test_links_with_no_http_in_front_are_removed_too():
    # "//host" is read by the browser as https://host; ftp:/mailto: also link.
    assert clean("See [prize](//evil.example/x) now") == "See prize now"
    assert clean("Get [it](ftp://evil.example/f).") == "Get it."
    assert clean("[mail me](mailto:a@evil.example)") == "mail me"
    assert clean("[x](javascript:alert(1)) z") == "x z"
    assert clean("A <mailto:a@evil.example> b") == "A b"


def test_pictures_from_unlisted_addresses_are_removed():
    assert clean("![cat](//evil.example/a.png) hi") == "cat hi"


def test_reference_style_links_to_unlisted_addresses_are_removed():
    text = "Read [this][1].\n\n[1]: //evil.example/x\n\nEnd"
    out = clean(text)
    assert "evil.example" not in out
    assert "Read [this][1]." in out and "End" in out
    kept = f"Read [this][1].\n[1]: {REAL}"
    assert clean(kept) == kept


def test_maths_in_brackets_is_not_mistaken_for_a_link():
    text = "The ratio [a](3:4) and the point [x](a:b) stay."
    assert clean(text) == text


def test_a_real_link_with_brackets_in_the_address_is_kept_whole():
    url = "https://example.org/wiki/Mercury_(planet)"
    allowed = {normalize_url(url)}
    markdown = f"Read [Mercury]({url}) for more."
    assert remove_unlisted_links(markdown, allowed) == markdown
    bare = f"Read {url} for more."
    assert remove_unlisted_links(bare, allowed) == bare


def test_streaming_also_removes_links_without_http():
    text = "Look [here](//evil.example/x) and [there](" + REAL + ") ok."
    for size in (1, 3, 7, 50):
        out = streamed(text, size)
        assert "evil.example" not in out
        assert REAL in out
