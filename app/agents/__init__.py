"""The run-time agents: three specialists, an adjudicator and a critic, arranged by ADK's workflow agents.

Models are called on Vertex AI by name, with this process's own identity (your
login on a laptop, the service account on Cloud Run); there is no API key.
"""

import os

os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "TRUE")
os.environ.setdefault("GOOGLE_CLOUD_PROJECT", "aibuilder2026")
os.environ.setdefault("GOOGLE_CLOUD_LOCATION", "global")

from functools import lru_cache

MODEL_FLASH = os.environ.get("MODEL_FLASH", "gemini-3.8-flash")
MODEL_PRO = os.environ.get("MODEL_PRO", "gemini-3.1-pro-preview")


def retry_options():
    """When Vertex AI is busy (429) or fails briefly (5xx), wait and try again: about 2, 4, 8, 16, 32 s, then give up.

    Three sites reviewed at once send bursts of calls; without this, one 429 failed a whole site.
    """
    from google.genai import types

    return types.HttpRetryOptions(attempts=6, initial_delay=2, max_delay=60, exp_base=2,
                                  http_status_codes=[408, 429, 500, 502, 503, 504])


def gemini(name: str):
    """A model for an ADK agent, with the retries above."""
    from google.adk.models.google_llm import Gemini

    return Gemini(model=name, retry_options=retry_options())


@lru_cache
def client():
    """One Gemini client for the process's single calls (the brief, the live check), with the same retries.

    One per process: google-genai closes a client when it is garbage-collected, even mid-call.
    """
    from google import genai
    from google.genai import types

    return genai.Client(http_options=types.HttpOptions(retry_options=retry_options()))
