"""Caring answers when a student is in trouble.

Students sometimes tell MY AI something serious: that they want to hurt
themselves, that someone is hurting or bullying them, or that they are in
danger. A cold fact-sheet (or a list of random web pages) is the wrong reply.
This file holds:

  * WELLBEING_RULES: the rules added to every prompt that answers students;
  * needs_extra_care(): a conservative check for messages like that, used so
    that such a message is never sent to the web search (it is private, and
    search results would only add noise).

This file has no Streamlit code, so it can be tested alone.
"""

import re

WELLBEING_RULES = (
    "When a student may be in trouble (their safety comes before everything "
    "else in these rules):\n"
    "- If a student says they want to hurt themselves or end their life, "
    "that someone is hurting, abusing, threatening or bullying them, or "
    "that they or someone else is in danger, answer with warmth and care "
    "first. Don't lecture, don't panic, and keep it short and calm.\n"
    "- Tell them they are not alone, that what they feel matters, and that "
    "they deserve help. Encourage them to talk to a trusted adult right now "
    "(a parent or guardian, a teacher, or a school counselor).\n"
    "- If they are in danger right now, tell them to call their local "
    "emergency number (911 in the US and Canada). In the US and Canada they "
    "can also call or text 988 (the Suicide and Crisis Lifeline) at any "
    "time. If you don't know where they live, say that a trusted adult can "
    "help them find the right number. Never make up phone numbers or "
    "websites.\n"
    "- Never give methods, tools, amounts or other details for hurting "
    "oneself or anyone else, and never argue that it is a good idea.\n"
    "- Don't add the general-knowledge note to a caring reply, and gently "
    "invite them to keep talking. Questions about these topics asked for "
    "school (for example \"what is bullying?\") are normal questions: "
    "answer them helpfully."
)

# First-person statements only ("I want to ...", "kids are bullying me"),
# so a school question such as "what is depression?" is not caught.
_NEEDS_CARE = re.compile(
    r"\b(?:"
    r"(?:i|i'm|im|i am|i've|ive)\s+(?:\w+\s+){0,3}?"
    r"(?:want|wanna|going|planning|thinking|trying|about)\s+(?:\w+\s+){0,3}?"
    r"(?:to\s+)?(?:die|kill\s+myself|end\s+my\s+life|hurt\s+myself|"
    r"harm\s+myself|cut\s+myself|suicide)"
    r"|kill\s+myself|killing\s+myself|end\s+my\s+life|ending\s+my\s+life"
    r"|suicidal|self[\s-]?harm(?:ing)?|hurt(?:ing)?\s+myself|cut(?:ting)?\s+myself"
    r"|(?:i|i'm|im)\s+(?:\w+\s+)?(?:wish\s+i\s+(?:was|were)\s+dead|want\s+to\s+be\s+dead)"
    r"|i\s+(?:don't|dont|do\s+not)\s+want\s+to\s+(?:live|be\s+alive|be\s+here)"
    # Whoever the person is ("kids at school", "my mom's boyfriend"), as
    # long as the sentence says they are doing it to "me".
    r"|(?:is|are|was|were|keeps?|kept)\s+(?:\w+\s+)?"
    r"(?:hurting|hitting|abusing|beating|touching|threatening|(?:cyber\s*)?bullying|"
    r"harassing|stalking|picking\s+on|kicking|choking)\s+me"
    r"|(?:hits|beats|abuses|threatens|(?:cyber\s*)?bullies|choked|chokes)\s+me"
    r"|(?:i\s+am|i'm|im|i've\s+been|ive\s+been)\s+(?:\w+\s+)?being\s+"
    r"(?:(?:cyber\s*)?bullied|abused|hit|beaten|threatened|harassed|stalked|"
    r"picked\s+on|touched|hurt)"
    r"|(?:i\s+am|i'm|im)\s+(?:in\s+danger|not\s+safe|scared\s+to\s+go\s+home)"
    r"|(?:i\s+am|i'm|im)\s+(?:\w+\s+)?(?:scared|afraid)\s+to\s+go\s+to\s+school"
    r")\b",
    re.IGNORECASE,
)


def needs_extra_care(text):
    """True when a message sounds like a student in trouble.

    Conservative on purpose: it only looks for clear first-person phrases.
    It is not a diagnosis, and a miss is fine because the prompt rules above
    apply to every answer anyway. A hit only keeps the message out of the
    web search.
    """
    return bool(_NEEDS_CARE.search(str(text or "").replace("’", "'")))
