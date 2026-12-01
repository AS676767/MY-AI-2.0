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
GEMINI_MODELS = [
    "gemini-3.5-flash",       # stable, free tier
    "gemini-3.1-flash-lite",  # stable, free tier, lighter
    "gemini-2.5-flash",       # stable, free tier
]

# Models used to understand pictures (they must accept images). Same family.
GEMINI_VISION_MODELS = list(GEMINI_MODELS)

GEMINI_TIMEOUT_SECONDS = 90
GEMINI_MAX_OUTPUT_TOKENS = 8000
