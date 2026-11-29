"""Search and prompt logic for MY AI.

This file has no Streamlit code, so it can be tested on its own.
"""

import logging
from urllib.parse import urlparse

from approved_sources import APPROVED_SOURCES

logger = logging.getLogger(__name__)

GENERAL_KNOWLEDGE_NOTE = (
    "ℹ️ *Note: I couldn't find this in my approved sources, "
    "so this answer comes from general knowledge.*"
)

NO_SOURCES_TEXT = "No information was found in the approved website database."


def domain_of(url):
    """Return the lowercase host of a URL without a leading 'www.'."""
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return ""
    if host.startswith("www."):
        host = host[len("www."):]
    return host


def get_approved_domains(sources=APPROVED_SOURCES):
    """Unique, sorted list of domains from the approved sources."""
    return sorted({domain_of(source) for source in sources} - {""})


def is_approved_url(url, approved_domains):
    """True if the URL is on an approved domain or one of its subdomains."""
    domain = domain_of(url)
    if not domain:
        return False
    return any(
        domain == approved or domain.endswith("." + approved)
        for approved in approved_domains
    )


def search_approved_websites(tavily_client, question, max_results=5):
    """Search approved websites with Tavily.

    Never raises: if Tavily is missing, fails, or returns something odd,
    an empty list is returned so the app can fall back to general knowledge.
    """
    if tavily_client is None:
        return []

    approved_domains = get_approved_domains()

    try:
        results = tavily_client.search(
            query=question,
            search_depth="basic",
            max_results=max_results,
            include_domains=approved_domains,
        )
    except Exception as error:
        logger.warning("Tavily search failed: %s", error)
        return []

    if not isinstance(results, dict):
        return []

    approved_results = []
    for result in results.get("results") or []:
        if not isinstance(result, dict):
            continue
        url = result.get("url", "")
        content = (result.get("content") or "").strip()
        if content and is_approved_url(url, approved_domains):
            approved_results.append({"url": url, "content": content})

    return approved_results


def build_source_context(matches):
    """Turn search matches into text for the system prompt."""
    if not matches:
        return NO_SOURCES_TEXT
    return "\n\n".join(
        f"Source URL: {item['url']}\nInformation: {item['content']}"
        for item in matches
    )


def build_system_message(matches):
    """System message telling the model how to answer.

    Approved sources come first and are cited. If they don't answer the
    question, simple common-knowledge questions may be answered from
    general knowledge, with a short note saying so.
    """
    content = (
        "You are MY AI, a friendly helper for students. "
        "Always use simple, clear, age-appropriate language.\n\n"
        "How to answer:\n"
        "1. If the APPROVED SOURCE INFORMATION below answers the question, "
        "answer from it and list the source URLs you used at the end under "
        "'Sources:'. Only cite URLs that appear in the information below.\n"
        "2. If the approved sources do not answer the question (or there are "
        "none), you may still answer simple, common-knowledge questions from "
        "your own general knowledge: basic facts, definitions, math, everyday "
        "science and how-to basics. When you do, do not list any sources or "
        "links, and end your answer with this exact note on its own line:\n"
        f"{GENERAL_KNOWLEDGE_NOTE}\n"
        "For greetings or small talk, just reply warmly; no note is needed.\n"
        "3. Never invent sources, URLs, quotes or facts, and never say "
        "information came from an approved source when it did not.\n"
        "4. If you are not sure, or the question needs current or specialized "
        "information (for example recent news, today's prices or scores, or "
        "specific medical, legal or financial advice), say honestly that you "
        "can't answer that reliably, and suggest checking a trusted source or "
        "asking a trusted adult such as a parent, teacher or doctor.\n"
        "5. Keep everything safe and appropriate for students.\n\n"
        f"APPROVED SOURCE INFORMATION:\n{build_source_context(matches)}"
    )
    return {"role": "system", "content": content}
