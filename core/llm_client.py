"""
Thin LLM wrapper. Swap providers by changing env vars only -- nothing else
in the codebase should import openai/anthropic directly.

Env vars:
  LLM_API_KEY      - required
  LLM_BASE_URL     - optional, defaults to OpenAI's API.
                      For Anthropic-compatible endpoints, point this at
                      your provider's OpenAI-compatible base URL.
  LLM_MODEL         - defaults to "gpt-4o-mini"; set to whatever your
                      provider calls its model (e.g. "claude-sonnet-4-6"
                      if using an OpenAI-compat proxy in front of Claude).
"""

import os
import json
from openai import OpenAI

_client = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        api_key = os.environ.get("LLM_API_KEY")
        if not api_key:
            raise RuntimeError("LLM_API_KEY env var is not set.")
        base_url = os.environ.get("LLM_BASE_URL")  # None -> openai default
        _client = OpenAI(api_key=api_key, base_url=base_url)
    return _client


def chat_json(system_prompt: str, user_prompt: str, temperature: float = 0.8) -> dict:
    """
    Calls the LLM and expects back a single JSON object. Strips markdown
    code fences defensively, raises if it still doesn't parse.
    """
    client = _get_client()
    model = os.environ.get("LLM_MODEL", "gpt-4o-mini")

    response = client.chat.completions.create(
        model=model,
        temperature=temperature,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    raw = response.choices[0].message.content.strip()

    # defensive strip of ```json ... ``` fences some models add despite instructions
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"LLM did not return valid JSON. Raw output:\n{raw}") from e
