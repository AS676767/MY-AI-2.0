"""Mathematical formulas in answers (written in LaTeX).

Streamlit shows LaTeX when it is written between dollar signs: `$x^2$` for a
formula inside a sentence and `$$ ... $$` for a formula on its own line.
Language models often write `\\( ... \\)` and `\\[ ... \\]` instead, which
would show up as plain, ugly text. So:

* MATH_RULES is added to every prompt that answers questions, asking the
  model to write formulas in LaTeX with dollar signs;
* stream_with_math_delimiters() fixes up the other style while the answer
  streams in, so a formula always shows as a proper formula.
"""

MATH_RULES = (
    "Mathematical formulas:\n"
    "- Write every mathematical formula, equation and expression with a "
    "variable, fraction, power, root or special symbol in LaTeX. Put a "
    "formula inside a sentence between single dollar signs, like $x^2 + 3$, "
    "and put an important formula on its own line between double dollar "
    "signs, like $$x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}$$.\n"
    "- Use only dollar signs for this. Do not use \\( \\) or \\[ \\], "
    "and do not put LaTeX inside code blocks.\n"
    "- Plain arithmetic in a sentence, such as 2 + 3 = 5, can stay as plain "
    "text.\n"
    "- A dollar sign that means money must be written as \\$, for example "
    "\\$5, so it is not mistaken for a formula."
)

# What the model might write, and what Streamlit needs instead.
_OPENERS = {"\\(": ("$", "\\)", "$"), "\\[": ("\n\n$$\n", "\\]", "\n$$\n\n")}
_MAX_FORMULA_CHARS = 2000   # a "formula" longer than this is just text


def _convert(text, state):
    """Convert complete \\( \\) / \\[ \\] formulas in `text`.

    `state` is a dict carrying what is still open between calls:
    state["open"] is the opening mark being waited on (or None) and
    state["held"] the text collected since it. Returns the text that is safe
    to show now.
    """
    out = []
    i = 0
    n = len(text)
    while i < n:
        if state["open"] is None:
            at = text.find("\\", i)
            if at == -1:
                out.append(text[i:])
                break
            out.append(text[i:at])
            pair = text[at:at + 2]
            if pair in _OPENERS:
                state["open"] = pair
                state["held"] = ""
                i = at + 2
            elif len(pair) == 1:
                # A lone backslash at the very end: the next piece decides.
                state["tail"] = "\\"
                break
            else:
                out.append(pair)
                i = at + 2
        else:
            before, after_mark, after = _OPENERS[state["open"]]
            end = text.find(after_mark, i)
            if end == -1:
                rest = text[i:]
                if rest.endswith("\\"):
                    # The closing mark may be split in two pieces ("\\" now,
                    # ")" next): keep the backslash for the next piece.
                    state["tail"] = "\\"
                    rest = rest[:-1]
                state["held"] += rest
                if len(state["held"]) > _MAX_FORMULA_CHARS:
                    out.append(state["open"] + state["held"])
                    state["open"] = None
                    state["held"] = ""
                break
            inner = (state["held"] + text[i:end]).strip()
            out.append(f"{before}{inner}{after}" if inner else "")
            state["open"] = None
            state["held"] = ""
            i = end + 2
    return "".join(out)


def stream_with_math_delimiters(pieces):
    """Wrap a stream of text pieces so \\( \\) and \\[ \\] become $ and $$.

    Text outside formulas is passed on straight away; a formula is shown as
    soon as its closing mark has arrived. Anything left half-finished when
    the stream ends is shown unchanged.
    """
    state = {"open": None, "held": "", "tail": ""}
    for piece in pieces:
        if not piece:
            continue
        text = state["tail"] + piece
        state["tail"] = ""
        # (A backslash at the very end of a piece, which may start or finish
        # a \( \) / \[ \] mark, is kept back by _convert for the next piece.)
        shown = _convert(text, state)
        if shown:
            yield shown
    leftover = ""
    if state["open"] is not None:
        leftover += state["open"] + state["held"]
    leftover += state["tail"]
    if leftover:
        yield leftover


def with_math_delimiters(text):
    """The same conversion for a finished piece of text."""
    return "".join(stream_with_math_delimiters([text]))
