"""Контракти даних між агентами: кожен агент повертає JSON за схемою Pydantic."""

from typing import Literal

from pydantic import BaseModel, Field

PipelineStage = Literal[
    "ingest",
    "identify",
    "enrich",
    "normalize",
    "export",
    "organize",
]

RiskCategory = Literal[
    "Data Loss",
    "Race Condition",
    "Crash Recovery",
    "External API",
    "Resource Exhaustion",
    "Input Injection",
]

Severity = Literal["low", "medium", "high"]


class PluginSpec(BaseModel):
    """Архітектурна специфікація плагіна конвеєра music-manager."""

    plugin_name: str = Field(
        description=(
            "Unique plugin identifier in snake_case (lowercase ASCII letters, "
            "digits, underscores), e.g. 'my_audio_plugin'."
        )
    )
    title: str = Field(description="Short human-readable title of the plugin")
    pipeline_stage: PipelineStage = Field(
        description=(
            "Processing stage in music-manager pipeline: "
            "ingest, identify, enrich, normalize, export, or organize."
        )
    )
    summary: str = Field(
        description="1-2 sentences explaining the plugin's single responsibility"
    )
    supported_formats: list[str] = Field(
        description=(
            "1-6 supported audio formats from: FLAC, MP3, OGG, OPUS, M4A, "
            "WAV, ALAC, AAC, APE, WV, AIFF, or ALL."
        )
    )
    actor_messages: list[str] = Field(
        description=(
            "2-6 kameo actor message contracts in format "
            "'MessageName: InputPayload -> OutputPayload'."
        )
    )
    lua_config_keys: list[str] = Field(
        description=(
            "2-6 Lua configuration keys in format "
            "'snake_case_key (type, default): purpose'."
        )
    )
    recovery_policy: str = Field(
        description=(
            "Idempotent crash recovery strategy compatible with music-manager "
            "SQLite WAL track status transitions."
        )
    )
    assumptions: list[str] = Field(
        description="Explicit assumptions and open questions without inventing facts"
    )


class PluginTestPlan(BaseModel):
    """Оцінка тестованості та план тестування плагіна."""

    testability: int = Field(
        ge=1,
        le=5,
        description="1 = untestable specification, 5 = fully testable specification",
    )
    missing_cases: list[str] = Field(
        description=(
            "Important edge cases not covered by the specification "
            "(corrupted files, missing tags, I/O errors, idempotency)"
        )
    )
    test_cases: list[str] = Field(
        description=(
            "3-6 concrete test cases in format 'Input / precondition -> Expected result'"
        )
    )


class ReliabilityRisk(BaseModel):
    """Конкретний ризик надійності або безпеки даних бібліотеки."""

    category: RiskCategory = Field(description="Risk category")
    severity: Severity = Field(description="Impact severity: low, medium, or high")
    description: str = Field(
        description="Concrete failure scenario specific to this plugin"
    )
    mitigation: str = Field(
        description="Actionable engineering safeguard in Rust/SQLite/Lua"
    )


class ReliabilityReview(BaseModel):
    """Рецензія надійності та безпеки даних музичної бібліотеки."""

    risks: list[ReliabilityRisk] = Field(
        description="2-5 concrete risks specific to this plugin"
    )


class Verdict(BaseModel):
    """Рішення архітектора-керівника щодо готовності специфікації."""

    decision: Literal["APPROVE", "REVISE"] = Field(
        description="APPROVE if ready for implementation, otherwise REVISE"
    )
    comments: list[str] = Field(
        description="At most 5 specific, actionable changes for plugin_architect"
    )
