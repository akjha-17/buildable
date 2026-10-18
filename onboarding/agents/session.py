"""Run one build-time agent session inside a stage, and show its work as the build's events.

Same pattern as run time (app/runs/review.py): an ADK Runner with an in-memory
session; every tool call becomes an event on the Build screen, and tokens add up
to a cost the build report shows.
"""

import json
import secrets

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from app.agents import MODEL_FLASH, MODEL_PRO

PRICES = {MODEL_FLASH: (1.50, 7.50), MODEL_PRO: (2.00, 12.00)}  # USD per million tokens (billing catalogue, 15 Oct)
QUIET_TOOLS = {"fetch_page"}  # shown under "Everything", not as headlines


class Usage:
    def __init__(self):
        self.calls, self.tokens_in, self.tokens_out, self.cost = 0, 0, 0, 0.0

    def add(self, model: str, metadata) -> None:
        if metadata is None:
            return
        tokens_in = metadata.prompt_token_count or 0
        tokens_out = (metadata.candidates_token_count or 0) + (getattr(metadata, "thoughts_token_count", 0) or 0)
        price_in, price_out = PRICES.get(model, PRICES[MODEL_FLASH])
        self.calls += 1
        self.tokens_in += tokens_in
        self.tokens_out += tokens_out
        self.cost += tokens_in / 1e6 * price_in + tokens_out / 1e6 * price_out

    def as_dict(self) -> dict:
        return {"model_calls": self.calls, "tokens_in": self.tokens_in, "tokens_out": self.tokens_out, "cost_usd": round(self.cost, 3)}


def _short(value, limit: int = 110) -> str:
    text = json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[: limit - 3] + "..."


async def run_session(agent, model: str, state: dict, message: str, emit, label: str, usage: Usage) -> dict:
    """Run the agent to the end; return the session's final state."""
    runner = Runner(agent=agent, app_name="onboarding", session_service=InMemorySessionService())
    session_id = f"{label}-{secrets.token_hex(3)}"
    session = await runner.session_service.create_session(app_name="onboarding", user_id="build", session_id=session_id, state=state)
    async for event in runner.run_async(user_id="build", session_id=session.id,
                                        new_message=types.Content(role="user", parts=[types.Part(text=message)])):
        usage.add(model, event.usage_metadata)
        if event.error_message:
            emit("warning", f"{label}: {event.error_message[:200]}", level="headline")
        for part in (event.content.parts if event.content and event.content.parts else []):
            if part.function_call:
                call = part.function_call
                args = dict(call.args or {})
                shown = args.get("query") or args.get("url") or args.get("title") or args.get("summary") or _short(args)
                emit("tool_call", f"{label} · {call.name}: {str(shown)[:150]}",
                     level="detail" if call.name in QUIET_TOOLS else "headline", agent=label, tool=call.name, arguments=args)
            elif part.function_response:
                result = part.function_response.response or {}
                problem = result.get("error") or result.get("refused")
                if problem:
                    emit("warning", f"{label} · {part.function_response.name} refused: {str(problem)[:160]}", agent=label)
    final = await runner.session_service.get_session(app_name="onboarding", user_id="build", session_id=session.id)
    return dict(final.state)
