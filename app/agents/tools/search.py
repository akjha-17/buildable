"""Search tools over the region's approved documents in Vertex AI Search (D12).

Each agent gets the tool for its own corpus. Every search is filtered to the
site's district plus statewide documents, and returns whole passages (about 500
tokens each) with the document's title, issuer, status and link. Every passage
returned is recorded in the session, so the citation check can confirm later that
a cited passage was really retrieved and that a quote really appears in it.
"""

import asyncio
import os
from functools import lru_cache

from google.adk.tools import ToolContext

PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "aibuilder2026")
MAX_PASSAGE_CHARS = 1800
SEARCHES_PER_AGENT = int(os.environ.get("SITING_SEARCHES_PER_AGENT", "6"))  # enough to cover a specialist's question


@lru_cache
def _client():
    from google.cloud import discoveryengine_v1 as de

    return de.SearchServiceClient()


def _search(region: str, corpus: str, district: str | None, query: str) -> list[dict]:
    from google.cloud import discoveryengine_v1 as de

    places = ", ".join(f'"{d}"' for d in ([district] if district else []) + ["statewide"])
    spec = de.SearchRequest.ContentSearchSpec
    request = de.SearchRequest(
        serving_config=(
            f"projects/{PROJECT}/locations/global/collections/default_collection/"
            f"engines/{region}-search/servingConfigs/default_search"
        ),
        query=query,
        page_size=5,
        filter=f'corpus: ANY("{corpus}") AND district: ANY({places})',
        content_search_spec=spec(search_result_mode=spec.SearchResultMode.CHUNKS),
    )
    passages = []
    for result in _client().search(request).results:
        chunk = result.chunk
        meta = dict(chunk.document_metadata.struct_data or {})
        doc_id = chunk.name.split("/documents/")[1].split("/")[0] if "/documents/" in chunk.name else meta.get("id", "")
        passages.append({
            "passage_id": f"{doc_id}#{chunk.id}",
            "doc_id": doc_id,
            "title": meta.get("title") or chunk.document_metadata.title,
            "issuer": meta.get("issuer"),
            "status": meta.get("status"),
            "date": meta.get("date"),
            "district": meta.get("district"),
            "url": meta.get("url") or chunk.document_metadata.uri,
            "pages": f"{chunk.page_span.page_start}-{chunk.page_span.page_end}" if chunk.page_span.page_start else None,
            "text": chunk.content[:MAX_PASSAGE_CHARS],
        })
    return passages


async def _search_tool(corpus: str, query: str, tool_context: ToolContext) -> dict:
    state = tool_context.state
    counter = f"searches_{tool_context.agent_name}"
    if int(state.get(counter) or 0) >= SEARCHES_PER_AGENT:
        return {"passages": [], "note": f"Search budget reached ({SEARCHES_PER_AGENT}). Write your findings with what you have; list what is missing as gaps."}
    state[counter] = int(state.get(counter) or 0) + 1
    try:
        passages = await asyncio.to_thread(_search, state["region"], corpus, state["site"].get("district"), query)
    except Exception as error:  # a tool returns an error for the agent to read, never raises
        return {"error": f"Search failed: {type(error).__name__}: {str(error)[:200]}"}
    key = f"passages_{corpus}"
    seen = {p["passage_id"] for p in state.get(key) or []}
    state[key] = list(state.get(key) or []) + [p for p in passages if p["passage_id"] not in seen]
    if not passages:
        return {"passages": [], "note": "No evidence found for this search. Say so, and record it as a gap."}
    return {"passages": passages}


async def search_water_docs(query: str, tool_context: ToolContext) -> dict:
    """Search the approved water documents: water supply, industrial-estate terms, recycled water, groundwater rules.

    Args:
        query: what to look for, in plain words, e.g. "MIDC industrial water supply rates Thane".
    """
    return await _search_tool("water", query, tool_context)


async def search_policy_docs(query: str, tool_context: ToolContext) -> dict:
    """Search the approved policy documents: national climate commitments, state data-centre and IT policy,
    power purchase rules, forest law, the state's draft rules for data centres.

    Args:
        query: what to look for, in plain words, e.g. "green energy open access eligibility".
    """
    return await _search_tool("policy", query, tool_context)


async def search_community_docs(query: str, tool_context: ToolContext) -> dict:
    """Search the approved community documents: residents' concerns, protests, petitions, local news.

    Args:
        query: what to look for, in plain words, e.g. "residents concerns data centre water Thane".
    """
    return await _search_tool("community", query, tool_context)
