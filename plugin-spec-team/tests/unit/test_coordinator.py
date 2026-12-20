"""Офлайн-тест просунутого кроку 12: координатор із експертами (single_turn)."""

import asyncio
from collections.abc import AsyncGenerator

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from app.coordinator import build_coordinator
from run_cli import run_once


class CallingLlm(BaseLlm):
    """Координатор делегує лише testing_expert і підсумовує його відповідь."""

    turn: int = 0

    async def generate_content_async(
        self, llm_request, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        instruction = str(llm_request.config.system_instruction or "")
        if "QA test engineer" in instruction:
            part = types.Part(
                text="- Перевірити пошкоджений FLAC без зміни вихідного файлу"
            )
        elif self.turn == 0:
            self.turn += 1
            part = types.Part(
                function_call=types.FunctionCall(
                    name="testing_expert",
                    args={"request": "Які тести потрібні для плагіна ReplayGain?"},
                )
            )
        else:
            part = types.Part(
                text="Підсумок: додати тест на пошкоджений FLAC та ідемпотентність."
            )
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


def test_coordinator_delegates_to_single_expert():
    result = asyncio.run(
        run_once(
            build_coordinator(CallingLlm(model="scripted")),
            "Які тести потрібні для плагіна ReplayGain?",
        )
    )
    authors = [step["author"] for step in result["trace"]]
    assert "testing_expert" in authors
    assert "architecture_expert" not in authors
    assert "reliability_expert" not in authors
    assert result["trace"][-1]["text"].startswith("Підсумок:")
