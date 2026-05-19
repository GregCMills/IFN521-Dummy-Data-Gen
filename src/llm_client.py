from __future__ import annotations

import os
from typing import Any, Type

import instructor
from openai import AsyncOpenAI
from pydantic import BaseModel

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-4o-mini"


def create_client(
    api_key: str | None = None,
    base_url: str | None = None,
) -> instructor.AsyncInstructor:
    key = api_key or os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise ValueError(
            "No API key provided. Set OPENROUTER_API_KEY env var or pass api_key."
        )
    url = base_url or OPENROUTER_BASE_URL

    openai_client = AsyncOpenAI(api_key=key, base_url=url)
    return instructor.from_openai(openai_client)


async def generate_response(
    client: instructor.AsyncInstructor,
    response_model: Type[BaseModel],
    system_prompt: str,
    survey_prompt: str,
    model: str = DEFAULT_MODEL,
    max_retries: int = 3,
    temperature: float = 0.8,
) -> BaseModel:
    result = await client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": survey_prompt},
        ],
        response_model=response_model,
        max_retries=max_retries,
        temperature=temperature,
    )
    return result
