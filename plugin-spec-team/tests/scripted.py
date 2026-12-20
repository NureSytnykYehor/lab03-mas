"""Підмінна модель для тестів: відповідає за сценарієм, без мережі і ключа API."""

import json
from collections.abc import AsyncGenerator

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import Field


class ScriptedLlm(BaseLlm):
    """script: {фрагмент системної інструкції: [відповідь1, відповідь2, ...]}.

    Агента впізнаємо за фрагментом його системної інструкції, тому порядок
    паралельних викликів у графі не впливає на результат тесту.
    """

    script: dict[str, list] = Field(default_factory=dict)
    calls: list[str] = Field(default_factory=list)

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        instruction = str(llm_request.config.system_instruction or "")
        for marker, replies in self.script.items():
            if marker in instruction:
                self.calls.append(marker)
                reply = replies.pop(0) if len(replies) > 1 else replies[0]
                if isinstance(reply, types.Part):
                    part = reply
                elif isinstance(reply, str):
                    part = types.Part(text=reply)
                else:
                    part = types.Part(text=json.dumps(reply, ensure_ascii=False))
                yield LlmResponse(content=types.Content(role="model", parts=[part]))
                return
        raise AssertionError(f"no scripted reply for instruction: {instruction[:100]}")
