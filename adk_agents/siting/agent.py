"""Play with the run-time agents in ADK's own web UI, on one real site from a real run.

    adk web adk_agents        (from the repo root; open http://localhost:8000 and pick "siting")

Type a run id and a site id, for example `20261015-e6e013 S-64`. The site, the
brief and the region pack are loaded from Firestore exactly as a real review
starts them, then the same agents run. ADK's trace shows every agent, tool call,
state change and model call. Nothing is written back to the run: it's a sandbox,
and each message is a full review (a few minutes, about $0.65).
"""

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # `adk` runs from its own folder; make `app` importable
os.environ.setdefault("SITING_ALLOW_DRAFT_PACKS", "1")

from google.adk.agents.callback_context import CallbackContext  # noqa: E402
from google.genai import types  # noqa: E402

from app.agents.pipeline import build_site_pipeline  # noqa: E402
from app.regions import load_pack  # noqa: E402
from app.runs.review import initial_state  # noqa: E402
from app.runs.store import FirestoreSitingStore  # noqa: E402

HOW = "Type a run id and a site id from that run's shortlist, for example: 20261015-e6e013 S-64"


def _reply(text: str) -> types.Content:
    return types.Content(role="model", parts=[types.Part(text=text)])


def load_site(callback_context: CallbackContext) -> types.Content | None:
    """Before the pipeline: put the site, the brief and the pack into the session, as a real review does."""
    if callback_context.state.get("site"):
        return None  # already loaded in this session
    content = callback_context.user_content
    text = " ".join(part.text or "" for part in (content.parts or [])) if content else ""
    match = re.search(r"(\d{8}-[0-9a-f]{6})\s+(S-\d+)", text)
    if not match:
        return _reply(HOW)  # returning content skips the agents
    store = FirestoreSitingStore()
    run = store.get_run(match.group(1))
    site = store.get_site(match.group(1), match.group(2)) if run else None
    if site is None:
        return _reply(f"No site {match.group(2)} in run {match.group(1)}. {HOW}")
    pack = load_pack(run.brief.region or "maharashtra")
    for key, value in initial_state(site, pack, run.brief.model_dump(), run.options).items():
        callback_context.state[key] = value
    return None


root_agent = build_site_pipeline()
root_agent.before_agent_callback = load_site
