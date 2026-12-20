"""Базова лінія: один LLM-агент виконує роботу всієї команди за один виклик."""

from google.adk import Agent
from google.adk.models.base_llm import BaseLlm
from pydantic import BaseModel

from .agents import LANGUAGE
from .schemas import PluginSpec, PluginTestPlan, ReliabilityReview


class SoloResult(BaseModel):
    """Об'єднана схема виходу одного агента — ідентична полям команди."""

    plugin_spec: PluginSpec
    qa_review: PluginTestPlan
    reliability_review: ReliabilityReview


def build_solo_agent(model: BaseLlm | str) -> Agent:
    """Створює одного агента з тією самою вихідною структурою даних."""
    return Agent(
        name="solo",
        model=model,
        description="Single-agent baseline producing spec, test plan, and risks.",
        instruction=f"""
You are a whole Rust software team in one person for the music-manager audio
library system (kameo actors, ProcessingPlugin pipeline, mlua Lua config,
SQLite WAL state store, lofty metadata I/O).
For the requested plugin idea, produce in ONE structured response:
1) plugin_spec: snake_case plugin_name (3-40 ASCII chars), pipeline_stage
   (ingest/identify/enrich/normalize/export/organize), 1-6 valid uppercase
   supported_formats (FLAC, MP3, OGG, OPUS, M4A, WAV, ALAC, AAC, APE, WV,
   AIFF, or ALL), 2-6 actor_messages in format "MessageName: Input -> Output",
   2-6 lua_config_keys starting with snake_case_key, concrete SQLite WAL
   recovery_policy, and explicit assumptions.
2) qa_review: testability (1-5), concrete missing_cases, and 3-6 test_cases
   in format "Input / precondition -> Expected result".
3) reliability_review: 2-5 concrete risks (Data Loss, Race Condition,
   Crash Recovery, External API, Resource Exhaustion, Input Injection) with
   severity (low/medium/high) and engineering mitigation.
{LANGUAGE}
""",
        output_schema=SoloResult,
        output_key="solo",
    )
