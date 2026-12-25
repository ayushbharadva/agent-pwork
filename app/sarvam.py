"""One place that creates the Sarvam client, so the key is read only here."""

import os
from functools import lru_cache

from sarvamai import SarvamAI

# Sarvam allows a number of requests per minute. When we are too fast, wait and try again up to 5 times.
PATIENT = {"max_retries": 5}


def get_api_key() -> str:
    key = os.environ.get("SARVAM_API_KEY")
    if not key:
        raise RuntimeError("SARVAM_API_KEY is missing. Run with: uv run --env-file .env ...")
    return key


@lru_cache  # make one client and reuse it
def get_client() -> SarvamAI:
    return SarvamAI(api_subscription_key=get_api_key())
