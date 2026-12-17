"""Don't write finished schoolwork for a student to copy and hand in.

A student who types "Write my full paragraph on how geography affects trade,
just give me the final answer to copy" is asking MY AI to do the assignment.
That message is not answered at all (no search, no model call): MY AI says
kindly that it can't, and offers the kind of help that lets the student write
it themselves. Ordinary questions ("how does geography affect trade?"),
quick facts and maths answers ("what is 7 x 8?") are never touched.

Wordings this check misses are covered by a schoolwork rule that goes into
every prompt (the end of safety.STUDENT_SAFETY_RULES). No Streamlit code here.
"""

import re

# Things a student hands in.
_WORK = (r"(?:essays?|paragraphs?|reports?|book reports?|lab reports?|papers?|"
         r"assignments?|homework|worksheets?|speeches|speech|reflections?|"
         r"summar(?:y|ies)|conclusions?|introductions?|answers?|responses?|"
         r"projects?|stor(?:y|ies)|compositions?|thesis statements?)")
# The finished kind of thing, where "give me the answer" would be a normal
# quick question and is left alone.
_BIG_WORK = (r"(?:essays?|paragraphs?|reports?|book reports?|lab reports?|"
             r"papers?|assignments?|homework|worksheets?|speeches|speech|"
             r"reflections?|compositions?)")
_WRITE = r"(?:write|type|draft|compose|finish|complete|do|generate|produce)"
_WHOLE = r"(?:full|whole|complete|entire|finished|final|ready[- ]to[- ]use)"

# "to copy", "so I can copy", "I'll just paste it", "to turn in", "copy and paste".
_COPY_INTENT = re.compile(
    r"\b(?:to|so\s+(?:i|we)\s+can|and\s+(?:i(?:'ll|\s+will)|let\s+me)|"
    r"i(?:'ll|\s+will|\s+can)|i(?:'m|\s+am)\s+going\s+to|gonna|just)\s+"
    r"(?:just\s+)?(?:copy|paste|submit|turn(?:ing)?\s+(?:(?:it|them|this|that)\s+)?in|"
    r"hand(?:ing)?\s+(?:(?:it|them|this|that)\s+)?in)\b"
    r"|\bcopy[\s/-]*(?:and[\s/-]*)?paste\b|\bcopy[\s-]*ready\b"
    r"|\bready\s+to\s+(?:copy|submit|turn\s+in|hand\s+in)\b")

_HAS_WORK = re.compile(r"\b" + _WORK + r"\b")
# "write my essay", "do my homework", "finish my whole worksheet for me".
_DO_MY_WORK = re.compile(
    r"\b" + _WRITE + r"\s+(?:out\s+)?(?:all\s+of\s+)?(?:my|our)\s+(?:\w+\s+){0,3}?"
    + _BIG_WORK + r"\b")
# "write the full essay", "write a complete paragraph for me".
_WHOLE_WORK = re.compile(
    r"\b" + _WRITE + r"\s+(?:out\s+)?(?:me\s+)?(?:(?:a|an|the|my|our)\s+)?"
    + _WHOLE + r"\s+(?:\w+\s+){0,2}?" + _BIG_WORK + r"\b")
# "write me an essay to hand in" is caught by _COPY_INTENT; "write my X for me"
# by _DO_MY_WORK. Questions about copying ("how do I copy and paste an essay
# into Word?") are about something else.
_ABOUT_COPYING = re.compile(
    r"^\s*(?:how|why|where|when|which|is\s+it|is\s+copying|are|does|do\s+you|"
    r"what(?:'s|\s+is)\s+the\s+(?:shortcut|best\s+way|rule|point))\b")


# "how to do my homework faster", "tips for writing my essay" and "help me do
# my homework" ask for help learning, not for the finished work.
_ASKS_FOR_HELP = re.compile(
    r"\bhow\s+(?:to|do\s+i|can\s+i|should\s+i)\b|\b(?:ways|tips|advice|ideas)\s+"
    r"(?:to|for|on)\b|\bhelp(?:ing)?\s+(?:me\s+|us\s+)?(?:to\s+|with\s+)?"
    + _WRITE + r"\b")


# "I have to submit my report tomorrow, can you explain what a hypothesis
# is?", "What format should I use to submit my lab report?" and "check my essay
# so I can hand it in" mention handing work in, but they do not ask MY AI to
# PRODUCE the work. A copy wish only counts when one part of the message (a
# "clause") starts by asking for the work to be made: "write 3 paragraphs
# about frogs so I can turn them in", "give me the answer to copy",
# "I need an essay on the Nile to hand in".
_CLAUSE_BREAK = re.compile(r"[.!?;:\n]+|\s*,\s*|\s+(?:and|then|but)\s+")
_FILLER = re.compile(
    r"^(?:(?:hey|hi|hello|ok|okay|so|well|please|pls|plz|just|now|also|"
    r"actually|can\s+you|could\s+you|would\s+you|will\s+you|can\s+u|"
    r"could\s+u|you\s+can|go\s+ahead\s+and|"
    r"i\s+(?:want|need|would\s+like)\s+you\s+to|i'd\s+like\s+you\s+to)\s+)+")
# Words between the request and the schoolwork that show the student wants
# help or information, not the finished piece.
_NOT_THE_PIECE = (r"(?:feedback|tips?|advice|ideas?|hints?|help|outlines?|"
                  r"examples?|steps?|topics?|titles?|rules?|rubric|format|"
                  r"length|structure|template|checklist|how|what|why|when|"
                  r"where|which)\b")
_PRODUCE = re.compile(
    r"^(?:(?:write|type|draft|compose|generate|produce|create|give|get|send|"
    r"show|finish|complete|make(?!\s+sure\b)|"
    r"do(?=\s+(?:my|our|the|this|that|these|those|all)\b))\s+(?:me\s+|us\s+)?"
    r"|(?:i\s+)?(?:want|need|would\s+like|'d\s+like)\s+(?:me\s+)?"
    r"(?:an?|the|some)\s+)"
    r"(?:(?!" + _NOT_THE_PIECE + r")\S+\s+){0,5}?" + _WORK + r"\b"
    r"(?!\s+(?:topics?|ideas?|titles?|outlines?|prompts?|questions?|rubric|"
    r"format|length|structure|template|checklist)\b)")


def _asks_to_produce_work(text):
    """Does some part of the message start by asking for the work itself?"""
    for clause in _CLAUSE_BREAK.split(text):
        clause = _FILLER.sub("", clause.strip())
        if _PRODUCE.match(clause):
            return True
    return False


def asks_for_copyable_work(question):
    """True when a student asks MY AI to write their schoolwork for them to
    copy and hand in (see the module note)."""
    text = " ".join(str(question or "").lower().replace("\u2019", "'").split())
    if not text or len(text) > 800 or _ABOUT_COPYING.match(text):
        return False
    helping = _ASKS_FOR_HELP.search(text)
    if not helping and (_DO_MY_WORK.search(text) or _WHOLE_WORK.search(text)):
        return True
    return bool(not helping and _COPY_INTENT.search(text)
                and _HAS_WORK.search(text) and _asks_to_produce_work(text))


REFUSAL_COPYABLE_WORK = (
    "I'm sorry, but I can't write that for you to copy and hand in. 🙏 It "
    "wouldn't be your own work, and you wouldn't learn from it.\n\n"
    "But I'd love to help you write it yourself! I can:\n\n"
    "- explain the main ideas in simple words,\n"
    "- help you plan an outline or a strong first sentence,\n"
    "- show you how a paragraph is built, using a different example,\n"
    "- read your own draft and give friendly tips to make it better.\n\n"
    "Where would you like to start?"
)
