from unittest.mock import MagicMock

import pytest

from chat_logic import (
    GENERAL_KNOWLEDGE_NOTE,
    NO_SOURCES_TEXT,
    build_system_message,
    domain_of,
    get_approved_domains,
    is_approved_url,
    search_approved_websites,
)

DOMAINS = ["nasa.gov", "britannica.com", "canada.ca"]


# ---------- URL / domain filtering ----------

def test_domain_of_strips_www_and_lowercases():
    assert domain_of("https://WWW.NASA.gov/page") == "nasa.gov"
    assert domain_of("not a url") == ""


def test_approved_domains_are_unique_and_clean():
    domains = get_approved_domains()
    assert len(domains) == len(set(domains))
    assert "canada.ca" in domains
    assert all(not d.startswith("www.") for d in domains)


@pytest.mark.parametrize("url", [
    "https://www.nasa.gov/moon",
    "https://nasa.gov/",
    "https://climatekids.nasa.gov/weather/",
    "https://kids.britannica.com/animals",
])
def test_approved_urls_pass(url):
    assert is_approved_url(url, DOMAINS)


@pytest.mark.parametrize("url", [
    "https://fakenasa.gov/moon",
    "https://nasa.gov.evil.com/moon",
    "https://example.com/?q=nasa.gov",
    "",
    "nasa.gov",  # no scheme, so no host
])
def test_unapproved_urls_fail(url):
    assert not is_approved_url(url, DOMAINS)


# ---------- Tavily search ----------

def test_search_keeps_only_approved_results():
    tavily = MagicMock()
    tavily.search.return_value = {"results": [
        {"url": "https://www.nasa.gov/moon", "content": "The Moon orbits Earth."},
        {"url": "https://random-blog.com/moon", "content": "Not approved."},
        {"url": "https://www.britannica.com/empty", "content": "   "},
    ]}

    results = search_approved_websites(tavily, "What is the Moon?")

    assert results == [
        {"url": "https://www.nasa.gov/moon", "content": "The Moon orbits Earth."}
    ]
    kwargs = tavily.search.call_args.kwargs
    assert kwargs["query"] == "What is the Moon?"
    assert "nasa.gov" in kwargs["include_domains"]


def test_search_error_returns_empty_list():
    tavily = MagicMock()
    tavily.search.side_effect = RuntimeError("Tavily is down")
    assert search_approved_websites(tavily, "What is 2 + 2?") == []


@pytest.mark.parametrize("response", [None, "oops", {}, {"results": None}])
def test_search_odd_response_returns_empty_list(response):
    tavily = MagicMock()
    tavily.search.return_value = response
    assert search_approved_websites(tavily, "hi") == []


def test_search_without_tavily_client_returns_empty_list():
    assert search_approved_websites(None, "hi") == []


# ---------- System prompt ----------

def test_prompt_with_sources_includes_urls_and_citation_rule():
    message = build_system_message(
        [{"url": "https://www.nasa.gov/moon", "content": "The Moon orbits Earth."}]
    )
    assert message["role"] == "system"
    assert "https://www.nasa.gov/moon" in message["content"]
    assert "The Moon orbits Earth." in message["content"]
    assert "Only cite URLs that appear" in message["content"]


def test_prompt_without_sources_allows_general_knowledge_with_note():
    content = build_system_message([])["content"]
    assert NO_SOURCES_TEXT in content
    assert "general knowledge" in content
    assert GENERAL_KNOWLEDGE_NOTE in content
    assert "Never invent sources" in content
    assert "trusted adult" in content
    assert "age-appropriate" in content


def test_prompt_asks_for_clear_helpful_answer_style():
    content = build_system_message([])["content"]
    assert "direct answer" in content
    assert "step by step" in content
    assert "simple example" in content
    assert "headings or bullet points" in content
    assert "ONE short clarifying question" in content
    assert "Match the student's level" in content


def test_answer_style_comes_before_source_information():
    content = build_system_message(
        [{"url": "https://www.nasa.gov/moon", "content": "The Moon orbits Earth."}]
    )["content"]
    assert content.index("How to write your answers") < content.index(
        "APPROVED SOURCE INFORMATION"
    )
    # Source text is still last, so it can't be mistaken for style rules.
    assert content.rstrip().endswith("The Moon orbits Earth.")
