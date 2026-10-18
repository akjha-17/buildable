"""The live check (D28): anything published after the pack was built, labelled unreviewed.

One Gemini call with Grounding with Google Search per question. Code then
resolves each source link to its real address and reads the page's publication
date where the page states one. Items older than the pack are dropped (the
reviewed corpus covers them). What is left goes back to the agent with
`reviewed: false`, and the dossier shows it in its own box, never mixed with
reviewed evidence. Two calls per agent per site; the run's options can turn it off.
"""

import asyncio
import os
import re
from datetime import date

from google.adk.tools import ToolContext

from app.agents import MODEL_FLASH, client

CALLS_PER_AGENT = int(os.environ.get("SITING_LIVE_CALLS_PER_AGENT", "2"))
DATE_PATTERNS = [
    r'"datePublished"\s*:\s*"(\d{4}-\d{2}-\d{2})',
    r'property="article:published_time"\s+content="(\d{4}-\d{2}-\d{2})',
    r'content="(\d{4}-\d{2}-\d{2})[^"]*"\s+property="article:published_time"',
    r'name="(?:publish|pubdate|date)[^"]*"\s+content="(\d{4}-\d{2}-\d{2})',
]


async def _resolve(url: str) -> tuple[str, str | None]:
    """(real url, publication date if the page states one)."""
    import httpx

    from onboarding.adapters.osm_extract import use_os_certificates

    use_os_certificates()
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=15, headers={"User-Agent": "Mozilla/5.0 (SitingUnderConstraint live check)"}) as http:
            response = await http.get(url)
            text = response.text[:400_000]
            found = next((m.group(1) for p in DATE_PATTERNS if (m := re.search(p, text))), None)
            return str(response.url), found
    except Exception:
        return url, None


async def news_since_pack(query: str, tool_context: ToolContext) -> dict:
    """Look on the web for anything published AFTER the region pack was built: a new policy, an order, news.

    Results are unreviewed: label them so, never rest a verdict only on them.
    Two calls per agent for each site.

    Args:
        query: what to look for, e.g. "Maharashtra data centre SOP notified" or "Thane data centre residents".
    """
    state = tool_context.state
    if not (state.get("options") or {}).get("live_check", True):
        return {"items": [], "note": "The live check is off for this run"}
    agent = tool_context.agent_name
    used = int(state.get(f"live_calls_{agent}") or 0)
    if used >= CALLS_PER_AGENT:
        return {"items": [], "note": f"Live-check limit reached ({CALLS_PER_AGENT} per agent per site)"}
    state[f"live_calls_{agent}"] = used + 1

    from google.genai import types

    pack_date = state.get("pack_built") or "2026-10-15"
    prompt = (
        f"Find news or official documents about: {query}. Region: {state.get('region_label')}, {state.get('country_name') or ''}. "
        f"Only items published after {pack_date}. For each, give one sentence on what it says and its date."
    )
    try:
        response = await client().aio.models.generate_content(
            model=MODEL_FLASH, contents=prompt,
            config=types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())], temperature=0.1),
        )
    except Exception as error:
        return {"error": f"Live check failed: {type(error).__name__}: {str(error)[:200]}"}
    metadata = response.candidates[0].grounding_metadata if response.candidates else None
    chunks = list(getattr(metadata, "grounding_chunks", None) or [])
    supports = list(getattr(metadata, "grounding_supports", None) or [])
    resolved = await asyncio.gather(*[_resolve(c.web.uri) for c in chunks if c.web])
    items = []
    for i, (chunk, (url, published)) in enumerate(zip([c for c in chunks if c.web], resolved)):
        if published and published <= pack_date:
            continue  # older than the pack: the reviewed corpus is the place for it
        said = [s.segment.text for s in supports if i in (s.grounding_chunk_indices or [])]
        items.append({
            "passage_id": f"live:{agent}:{used + 1}:{i}",
            "title": chunk.web.title,
            "url": url,
            "published": published or "date not stated on the page",
            "text": " ".join(said)[:800] or (response.text or "")[:400],
            "reviewed": False,
            "found_on": date.today().isoformat(),
        })
    key = f"passages_live_{agent}"
    state[key] = list(state.get(key) or []) + items
    return {"items": items, "note": "Unreviewed: found after the pack was built. Label it so in your findings."}
