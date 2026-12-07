"""The upload and message limits are set up where students meet them."""

import os
import tomllib
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

import book_reader
import chat_logic
import vision_analysis
from tests.test_app_fallback import APP_PATH, fake_groq

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_streamlit_upload_limit_matches_the_book_limit():
    with open(os.path.join(ROOT, ".streamlit", "config.toml"), "rb") as f:
        config = tomllib.load(f)
    limit_mb = config["server"]["maxUploadSize"]
    assert limit_mb == book_reader.MAX_UPLOAD_BYTES // (1024 * 1024)
    # A picture is limited more strictly than the file box allows.
    assert vision_analysis.MAX_UPLOAD_BYTES <= limit_mb * 1024 * 1024


def test_chat_box_stops_messages_longer_than_the_model_reads():
    tavily_client = MagicMock()
    tavily_client.search.return_value = {"results": []}
    env = {"GROQ_API_KEY": "test", "TAVILY_API_KEY": "test"}
    with patch.dict(os.environ, env, clear=False), \
         patch("groq.Groq", return_value=fake_groq("ok")), \
         patch("tavily.TavilyClient", return_value=tavily_client):
        app = AppTest.from_file(APP_PATH, default_timeout=30)
        app.run()
    assert app.chat_input[0].proto.max_chars == chat_logic.HISTORY_MAX_CHARS
