# MY AI 2.0 – TODO

Work through these from top to bottom. One item per pull request.

- [x] **Answer simple questions without approved sources.** If approved sources cover the question, answer from them and cite their URLs. If not, answer simple common-knowledge questions from general knowledge with a short note saying so; never invent sources; send current or specialized questions (news, medical, legal, financial) to a trusted source or trusted adult. A Tavily error, empty result or missing Tavily key falls back to general knowledge instead of showing an error. (Logic in `chat_logic.py`, tests in `tests/`.)
- [ ] **Make "Recent conversations" clickable.** Clicking a past chat in the sidebar should reopen it (and save the current chat first, so nothing is lost).
- [ ] **Define the missing `.main-title` and `.subtitle` CSS.** The welcome heading and subtitle use these classes, but no styles exist, so they show up as plain text.
- [ ] **Guard against empty answers from the model.** `openai/gpt-oss-120b` is a reasoning model; its thinking counts toward `max_tokens=1000`, so a long think can leave an empty reply. Show a friendly retry message when the answer is empty, and consider raising the limit or setting a lower reasoning effort.
- [ ] **Remove links the model made up.** After the answer comes back, check every URL in it against the approved-source URLs that were actually sent, and strip any that weren't (a safety net for "never invent sources").
- [ ] **Show sources as clickable links under each answer.** Keep the citations in the text, and also list the approved pages used in a small "Sources" section so students can open them.
- [ ] **Respect page paths in approved sources.** Some sources are a section of a site (e.g. `bbc.co.uk/bitesize`, `mayoclinic.org`, `my.clevelandclinic.org/health`, `merckmanuals.com/home`), but filtering is by domain only, so all of `bbc.co.uk` (including news) is allowed. Decide whether results should be limited to those paths and add tests.
- [ ] **Limit how much chat history is sent to the model.** Every past message goes to Groq on every turn; long chats get slow and may hit the model's limit. Send only the last several messages.
- [ ] **Connect `rag.py` to the app, or remove it.** It isn't used by `app.py`, its imports are scattered through the file, it defines its own `search_approved_websites` that clashes in name with the app's, and it pulls in large packages (`chromadb`, `sentence-transformers`) that slow down deployment. Either wire the saved knowledge base into answers (checked before Tavily) or delete it and drop those requirements.
- [ ] **Expand the README.** Add what the app does, local setup (`pip install -r requirements.txt`, `.streamlit/secrets.toml` with `GROQ_API_KEY` and `TAVILY_API_KEY`), running tests, and deploying on Streamlit Community Cloud.
- [ ] **Pin package versions in `requirements.txt`.** Unpinned packages can change and break the site without any code change.
- [ ] **Friendlier error message.** When Groq fails, the app shows the raw technical error to students. Show a simple "Sorry, something went wrong, please try again" and log the details instead.
