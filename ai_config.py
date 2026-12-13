"""Gemini settings in one place (easy to change).

MY AI uses Groq for normal chat because it is fast. The heavy jobs (books,
and later pictures) use Google Gemini through the official `google-genai`
package, with Gaurav's FREE-tier key (`GEMINI_API_KEY`).

Only models that are available on Gemini's free tier belong here. Google
changes its model list from time to time: check
https://ai.google.dev/gemini-api/docs/pricing and edit the lists below.
"""

# Tried in order. If one is busy (free-tier limits are per model) or missing,
# the next one is tried. If all fail, MY AI falls back to Groq.
# Checked December 2026 against Google's pricing and deprecations pages: all of
# these are "Free of charge" on the free tier.
#   - gemini-3.8-flash and gemini-3.6-flash: the current Flash models.
#   - gemini-3.5-flash-lite and gemini-3.1-flash-lite: lighter, with their own
#     separate free allowance (3.1-flash-lite is due to shut down on 2027-05-07,
#     which is why it is last).
# gemini-3.5-flash was removed because Google now sends it to gemini-3.6-flash
# (the same free allowance would be asked twice), and gemini-2.5-flash was
# removed because it is only served to keys that used it before, so a new
# key can get "not found".
GEMINI_MODELS = [
    "gemini-3.8-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
]

# Gemini models that are retired, only reachable by old keys, or just an
# alias for another model in the list. A test makes sure none of them creeps
# back into the lists above; add to this list when Google retires another one.
RETIRED_GEMINI_MODELS = frozenset({
    "gemini-3.5-flash",
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
})

# Models used to understand pictures (they must accept images). Same family.
GEMINI_VISION_MODELS = list(GEMINI_MODELS)

# Groq vision models, tried in order, used for pictures when there is no Gemini
# key or Gemini fails. Check https://console.groq.com/docs/vision for the
# current list (Groq changes it from time to time). Checked December 2026:
# qwen/qwen3.8-27b is the only generally available Groq vision model.
# meta-llama/llama-4-scout-17b-16e-instruct was shut down on 2026-07-17, so it
# was removed (every fallback used to waste a failed request on it first).
GROQ_VISION_MODELS = [
    "qwen/qwen3.8-27b",
]

# Groq models that Groq has shut down. A test makes sure none of them creeps
# back into the lists above; add to this list when Groq retires another one.
RETIRED_GROQ_MODELS = frozenset({
    "meta-llama/llama-4-scout-17b-16e-instruct",
})

GEMINI_TIMEOUT_SECONDS = 90
GEMINI_MAX_OUTPUT_TOKENS = 8000

# ---- Creating pictures (P10) ----
# Google's pricing page (checked December 2026) lists every Gemini and Imagen
# image-generation model as "Not available" on the free tier, so pictures are
# made with Cloudflare Workers AI instead: it has a free allowance of 10,000
# "neurons" a day (enough for hundreds of small pictures) and needs no card.
# Re-check https://ai.google.dev/gemini-api/docs/pricing now and then: if a
# Gemini image model ever becomes free, it can replace this.
IMAGE_GEN_MODEL = "@cf/black-forest-labs/flux-1-schnell"
IMAGE_GEN_STEPS = 4               # 1-8; more steps = nicer but slower and costs more
IMAGE_GEN_TIMEOUT_SECONDS = 60
IMAGE_GEN_MAX_REQUEST_CHARS = 400   # longest description a student can send
# Keeps the free daily allowance from being used up by one visitor.
IMAGE_GEN_MAX_PER_SESSION = 6
