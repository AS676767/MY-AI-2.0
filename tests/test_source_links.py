from link_guard import urls_in_text
from source_links import (
    MAX_LISTED_SOURCES, cited_sources, source_label, sources_markdown)

MATCHES = [
    {"url": "https://www.nasa.gov/moon", "content": "The Moon orbits Earth."},
    {"url": "https://www.britannica.com/place/Moon", "content": "More."},
    {"url": "https://kids.nationalgeographic.com/space", "content": "Space."},
]


def test_urls_in_text_finds_bare_and_markdown_links_without_punctuation():
    text = ("See https://a.org/x, and [B](https://b.org/y). "
            "Again https://a.org/x!")
    assert urls_in_text(text) == ["https://a.org/x", "https://b.org/y"]


def test_only_cited_pages_are_listed_in_the_order_cited():
    answer = ("Moon facts.\n\nSources:\n- https://www.britannica.com/place/Moon\n"
              "- [NASA](https://www.nasa.gov/moon)")
    sources = cited_sources(answer, MATCHES)
    assert [s["url"] for s in sources] == [
        "https://www.britannica.com/place/Moon", "https://www.nasa.gov/moon"]


def test_general_knowledge_answer_has_no_sources():
    assert cited_sources("2 + 2 = 4", MATCHES) == []
    assert cited_sources("2 + 2 = 4", []) == []
    assert cited_sources("", None) == []


def test_a_link_that_was_not_sent_to_the_model_is_never_listed():
    answer = "See https://invented.example/moon and https://www.nasa.gov/moon"
    assert [s["url"] for s in cited_sources(answer, MATCHES)] == [
        "https://www.nasa.gov/moon"]


def test_same_page_written_differently_is_listed_once():
    answer = ("http://nasa.gov/moon/ and https://www.nasa.gov/moon "
              "and https://www.nasa.gov/moon#top")
    assert len(cited_sources(answer, MATCHES)) == 1


def test_list_is_capped():
    matches = [{"url": f"https://www.nasa.gov/p{i}", "content": "x"}
               for i in range(20)]
    answer = " ".join(m["url"] for m in matches)
    assert len(cited_sources(answer, matches)) == MAX_LISTED_SOURCES


def test_label_is_short_and_readable():
    assert source_label("https://www.nasa.gov/moon/") == "nasa.gov/moon"
    long_url = "https://www.nasa.gov/" + "a" * 100
    assert len(source_label(long_url)) <= 60


def test_markdown_has_clickable_links_and_escapes_brackets():
    sources = [{"url": "https://en.wikipedia.org/wiki/Moon_(satellite)",
                "label": "wikipedia [x]"}]
    text = sources_markdown(sources)
    assert text.startswith("**Sources**")
    assert ("[wikipedia (x)](https://en.wikipedia.org/wiki/Moon_%28satellite%29)"
            in text)
    assert sources_markdown([]) == ""


def test_fandom_pages_get_a_disclosure_note_once():
    from source_links import community_note, community_notes
    sources = [
        {"url": "https://minecraft.fandom.com/wiki/Creeper", "label": "a"},
        {"url": "https://www.fandom.com/articles/x", "label": "b"},
        {"url": "https://www.nasa.gov/moon", "label": "c"},
    ]
    notes = community_notes(sources)
    assert len(notes) == 1 and "community-written" in notes[0]
    text = sources_markdown(sources)
    assert text.count("community-written") == 1
    assert "Fandom" in text
    assert community_note("https://notfandom.com/x") == ""
    assert community_note("https://fandom.com.evil.org/x") == ""


def test_no_note_for_ordinary_sources():
    text = sources_markdown([{"url": "https://www.nasa.gov/moon", "label": "nasa.gov/moon"}])
    assert "Note:" not in text


def test_system_prompt_tells_model_to_disclose_fandom():
    from chat_logic import build_system_message
    content = build_system_message([])["content"]
    assert "Fandom" in content and "may contain mistakes" in content
