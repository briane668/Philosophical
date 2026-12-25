"""Explicitly enabled, fixed-origin OpenAI transport. No retries or conversation storage."""

import json
import os
import re

import httpx

from .dialogue import Draft, prompt_data

CANDIDATES = {
    "mini": ("OPENAI_MINI_MODEL", "gpt-6-luna"),
    "quality": ("OPENAI_QUALITY_MODEL", "gpt-6.1-terra"),
}


def enabled():
    return os.getenv("ENABLE_OPENAI") == "1" and bool(
        os.getenv("OPENAI_API_KEY", "").strip()
    )


def use_proxy():
    """Honor system proxy and CA settings only when explicitly requested."""
    return os.getenv("OPENAI_USE_PROXY") == "1"


def models():
    result = {"guided": "本機引導"}
    if os.getenv("OLLAMA_MODEL"):
        result["ollama"] = os.environ["OLLAMA_MODEL"]
    if enabled():
        for key, (env, default) in CANDIDATES.items():
            if name := os.getenv(env, default).strip():
                result[key] = name
    return result


async def post(endpoint, body):
    if not enabled():
        raise RuntimeError("OpenAI disabled")
    async with httpx.AsyncClient(timeout=45, trust_env=use_proxy()) as client:
        response = await client.post(
            "https://api.openai.com/v1/" + endpoint,
            json=body,
            headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
        )
        response.raise_for_status()
        return response.json()


class OpenAI:
    def __init__(self, model):
        self.model = model
        self.usage = {}
        self.resolved = None

    async def generate(self, request, evidence, follow):
        prompt, data = prompt_data(request, evidence)
        # Only send JSON schema features supported by strict structured outputs.
        properties = {field: {"type": "string"} for field in Draft.model_fields}
        properties["evidence_id"]["enum"] = list(evidence)
        schema = {
            "type": "object",
            "properties": properties,
            "additionalProperties": False,
            "required": list(properties),
        }
        # Reasoning tokens count toward the completion limit.
        reasoning = (
            {"reasoning_effort": "low", "max_completion_tokens": 2500}
            if re.match(r"gpt-[5-9]", self.model)
            else {"max_completion_tokens": 900}
        )
        result = await post(
            "chat/completions",
            {
                "model": self.model,
                "store": False,
                **reasoning,
                "messages": [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
                ],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "reflection",
                        "strict": True,
                        "schema": schema,
                    },
                },
            },
        )
        choice = result["choices"][0]
        self.resolved = result.get("model")
        self.usage = {
            k: int(result.get("usage", {}).get(k, 0))
            for k in ("prompt_tokens", "completion_tokens")
        }
        if choice["finish_reason"] != "stop" or choice["message"].get("refusal"):
            raise ValueError("Incomplete response")
        return Draft.model_validate_json(choice["message"]["content"])
