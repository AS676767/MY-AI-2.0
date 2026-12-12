import os
import sys

# Let tests import app modules from the project folder.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest


@pytest.fixture(autouse=True)
def _forget_remembered_searches():
    """Each test starts with no remembered Tavily searches."""
    import chat_logic
    chat_logic.clear_search_cache()
    yield
    chat_logic.clear_search_cache()


@pytest.fixture(autouse=True)
def _forget_gemini_pauses():
    """Each test starts with every Gemini model free to be asked."""
    import gemini_client
    gemini_client.reset_pauses()
    yield
    gemini_client.reset_pauses()
