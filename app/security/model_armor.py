"""Model Armor: Google Cloud's screening of text going into and coming out of a model (D49).

Model Armor reads a piece of text against a *template*, a saved set of filters, and
says which filters matched:

  prompt injection and jailbreak   text written to steer the model ("ignore your rules…")
  responsible AI                   hate speech, harassment, sexually explicit, dangerous content
  sensitive data                   card numbers, passwords, API keys and the like (Sensitive Data Protection)

It only *reports*. What a match means is code's decision, here, per D49: a live
input that matches (a chat message, a model's reply to it) is blocked and logged;
a document found during a region build is kept, marked flagged, for a person to
decide at checkpoint B.

The templates live in `asia-south1` (Mumbai), next to Cloud Run. They are created by
`python -m scripts.setup_model_armor`. Each call goes to the regional endpoint
`modelarmor.asia-south1.rep.googleapis.com` with this process's own identity (your
login on a laptop, the service account on Cloud Run: role `roles/modelarmor.user`).

The safety net: Model Armor must never break the chat. A check that fails or takes
longer than MODEL_ARMOR_WAIT_S (4 s) lets the text through, logged, with the code's own
checks still in place (MODEL_ARMOR_FAIL_CLOSED=1 blocks instead). MODEL_ARMOR=off skips
screening altogether (tests do).
"""

import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field

log = logging.getLogger(__name__)
PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "aibuilder2026")
LOCATION = os.environ.get("MODEL_ARMOR_LOCATION", "asia-south1")
# Two checks and the brief call (45 s) stay inside Firebase Hosting's 60 s rewrite.
WAIT_S = float(os.environ.get("MODEL_ARMOR_WAIT_S", "4"))
_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="model-armor")
TEMPLATES = {
    "chat": "buildable-chat",  # the Brief screen's conversation
}
FILTER_WORDS = {
    "pi_and_jailbreak": "prompt injection and jailbreak",
    "rai": "responsible AI",
    "sdp": "sensitive data",
    "malicious_uris": "malicious URL",
    "csam": "child safety",
    "hate_speech": "hate speech",
    "harassment": "harassment",
    "sexually_explicit": "sexually explicit",
    "dangerous": "dangerous content",
}


class Screening(BaseModel):
    """One Model Armor check, as the run records and the screens show it."""

    template: str = Field(description="Which template screened it, e.g. buildable-chat")
    direction: Literal["prompt", "response", "document"]
    matched: bool = Field(description="True when any filter matched")
    filters: list[str] = Field(default_factory=list, description="The filters that matched, in words, with confidence")
    error: str | None = Field(None, description="Set when the screening call itself failed")
    ms: int = Field(0, description="How long the call took")
    skipped: bool = Field(False, description="True when screening is switched off (MODEL_ARMOR=off)")

    @property
    def blocked(self) -> bool:
        """Code's rule for live inputs: a match blocks; a failed check passes unless fail-closed is set."""
        if self.skipped:
            return False
        if self.error:
            return os.environ.get("MODEL_ARMOR_FAIL_CLOSED") == "1"
        return self.matched

    def summary(self) -> str:
        if self.skipped:
            return "Model Armor: off"
        if self.error:
            return f"Model Armor: screening failed ({self.error[:80]})"
        if self.matched:
            return f"Model Armor: {', '.join(self.filters)}"
        return "Model Armor: no filter matched"


def enabled() -> bool:
    return os.environ.get("MODEL_ARMOR", "on").lower() not in ("off", "0", "false")


def template_name(use: str) -> str:
    return f"projects/{PROJECT}/locations/{LOCATION}/templates/{TEMPLATES[use]}"


@lru_cache
def _client():
    from google.cloud import modelarmor_v1

    return modelarmor_v1.ModelArmorClient(client_options={"api_endpoint": f"modelarmor.{LOCATION}.rep.googleapis.com"})


def matched_filters(result: dict) -> list[str]:
    """The filters that matched in a sanitization result (as a dict), in words with their confidence.

    Model Armor nests each filter's result one level down ("rai" holds one result per
    category), so the walk looks for every `match_state: MATCH_FOUND` and names it by
    the nearest key that is a filter's name.
    """
    found = []

    def walk(node, name):
        if isinstance(node, dict):
            if node.get("match_state") == "MATCH_FOUND" and name in FILTER_WORDS:
                level = str(node.get("confidence_level") or "").replace("_AND_ABOVE", "").lower()
                found.append(FILTER_WORDS[name] + (f" ({level})" if level and level != "detection_confidence_level_unspecified" else ""))
            for key, value in node.items():
                walk(value, key if key in FILTER_WORDS else name)
        elif isinstance(node, list):
            for value in node:
                walk(value, name)

    for name, value in (result.get("filter_results") or {}).items():
        walk(value, name)
    # "rai" matches when any category does: name the categories, not the group as well
    if any(f.split(" (")[0] in ("hate speech", "harassment", "sexually explicit", "dangerous content") for f in found):
        found = [f for f in found if not f.startswith("responsible AI")]
    return list(dict.fromkeys(found))


def _call(direction: str, use: str, text: str, prompt: str | None = None) -> dict:
    """One request to Model Armor; its answer as a dict, with enums as names ("MATCH_FOUND", not 2)."""
    from google.cloud import modelarmor_v1

    data = modelarmor_v1.DataItem(text=text)
    if direction == "prompt":
        request = modelarmor_v1.SanitizeUserPromptRequest(name=template_name(use), user_prompt_data=data)
        response = _client().sanitize_user_prompt(request=request, timeout=10, retry=None)
    else:
        request = modelarmor_v1.SanitizeModelResponseRequest(name=template_name(use), model_response_data=data, user_prompt=prompt or "")
        response = _client().sanitize_model_response(request=request, timeout=10, retry=None)
    return type(response.sanitization_result).to_dict(response.sanitization_result, use_integers_for_enums=False)


def _screen(direction: str, use: str, text: str, prompt: str | None = None) -> Screening:
    """Screen one text. Never raises and never takes longer than WAIT_S: a failure is a Screening with `error` set."""
    name = TEMPLATES[use]
    if not enabled():
        return Screening(template=name, direction=direction, matched=False, skipped=True)
    started = time.monotonic()
    elapsed = lambda: int((time.monotonic() - started) * 1000)
    try:
        # On a thread, so the cap also covers connecting and fetching credentials, which the request's own timeout doesn't.
        result = _pool.submit(_call, direction, use, text, prompt).result(timeout=WAIT_S)
        matched = result.get("filter_match_state") == "MATCH_FOUND"
        if not matched and result.get("invocation_result") != "SUCCESS":
            raise RuntimeError(f"incomplete: {result.get('invocation_result')}")  # some filters didn't run: not a pass
        return Screening(template=name, direction=direction, matched=matched, filters=matched_filters(result), ms=elapsed())
    except Exception as error:
        # The details go to the log only: the Screening reaches the browser.
        log.warning("Model Armor could not screen a %s: %s: %s", direction, type(error).__name__, str(error)[:200])
        return Screening(template=name, direction=direction, matched=False, error=type(error).__name__, ms=elapsed())


def keep_warm(every_s: float = 240) -> None:
    """Connect now and every few minutes, so no person's message meets a cold connection. Runs on its own thread."""
    while enabled():
        try:
            _call("prompt", "chat", "warm-up")
        except Exception as error:
            log.warning("Model Armor warm-up failed: %s", type(error).__name__)
        time.sleep(every_s)


def screen_prompt(text: str, use: str = "chat") -> Screening:
    """Screen text before a model reads it."""
    return _screen("prompt", use, text)


def screen_response(text: str, prompt: str | None = None, use: str = "chat") -> Screening:
    """Screen a model's text before anyone sees it. The prompt that produced it helps Model Armor judge it."""
    return _screen("response", use, text, prompt)
