"""LLM-агенти команди проєктування плагінів music-manager.

Модель передається параметром: той самий код працює з Gemini API
і з підмінною моделлю в офлайн-тестах.
"""

from google.adk import Agent
from google.adk.models.base_llm import BaseLlm

from .schemas import PluginSpec, PluginTestPlan, ReliabilityReview, Verdict

LANGUAGE = (
    "Write all human-readable descriptions in Ukrainian; keep snake_case "
    "identifiers, Rust/kameo message names, audio format codes (FLAC, MP3, "
    "OPUS, etc.), enum literals, and '->' arrows in ASCII/English."
)


def build_agents(model: BaseLlm | str) -> dict[str, Agent]:
    """Створює 4 спеціалізованих LLM-агентів зі схемами Pydantic і ключами стану."""
    architect = Agent(
        name="plugin_architect",
        model=model,
        description=(
            "Designs a structured music-manager ProcessingPlugin specification "
            "(kameo actor messages, Lua config, crash recovery)."
        ),
        instruction=f"""
You are a Rust plugin architect for the music-manager audio library system
(kameo actor model, sequential ProcessingPlugin pipeline, mlua Lua config,
SQLite WAL state store, lofty metadata I/O).
Original user plugin request (ALWAYS design strictly for this request):
{{request}}

Turn the user's plugin request above into ONE concrete PluginSpec:
- plugin_name in snake_case (3-40 ASCII chars, e.g. my_audio_plugin).
- pipeline_stage from: ingest, identify, enrich, normalize, export, organize.
- supported_formats: 1-6 valid uppercase format codes (FLAC, MP3, OGG, OPUS,
  M4A, WAV, ALAC, AAC, APE, WV, AIFF, or ALL).
- actor_messages: 2-6 kameo actor contracts strictly in format
  "MessageName: InputPayload -> OutputPayload".
- lua_config_keys: 2-6 keys strictly starting with a snake_case key, e.g.
  "max_retries (integer, 3): максимальна кількість повторних спроб".
- recovery_policy: concrete idempotent crash recovery compatible with SQLite WAL.
Do not invent facts about undocumented modules; put unknowns into assumptions.
Knowledge base context (may be empty): {{kb_context?}}
Previous draft to refine (empty on first draft): {{plugin_spec?}}
Feedback from the previous review (empty on the first draft): {{feedback?}}
{LANGUAGE}
""",
        output_schema=PluginSpec,
        output_key="plugin_spec",
    )

    qa = Agent(
        name="qa_engineer",
        model=model,
        description="Evaluates plugin spec testability and proposes test cases.",
        instruction=f"""
You are a QA engineer specializing in audio processing pipelines.
The PluginSpec JSON is given as input.
Rate testability from 1 to 5, list concrete missing_cases (corrupted audio
files, missing or read-only tags, disk/API failures, idempotent retries,
boundary config values), and write 3-6 concrete test_cases strictly in format
"Input / precondition -> Expected result".
Do not rewrite the plugin specification.
{LANGUAGE}
""",
        output_schema=PluginTestPlan,
        output_key="qa_review",
    )

    reliability = Agent(
        name="reliability_reviewer",
        model=model,
        description=(
            "Audits reliability, crash recovery, and library data safety risks."
        ),
        instruction=f"""
You are a reliability and data-safety engineer for music-manager.
The PluginSpec JSON is given as input.
Identify 2-5 concrete risks strictly tied to THIS plugin using categories:
Data Loss, Race Condition, Crash Recovery, External API, Resource Exhaustion,
or Input Injection. Assign severity (low, medium, high) and a concrete
engineering mitigation (atomic file replace, temp files, rate limiting,
SQLite transaction boundaries, bounded concurrency, path/tag sanitization).
No generic advice. Do not rewrite the plugin specification.
{LANGUAGE}
""",
        output_schema=ReliabilityReview,
        output_key="reliability_review",
    )

    lead = Agent(
        name="lead_reviewer",
        model=model,
        description="Approves the plugin specification or requests focused revisions.",
        instruction=f"""
You are the lead architect of music-manager. Decide whether the plugin
specification is ready for implementation.
Plugin specification: {{plugin_spec}}
QA review: {{qa_review}}
Reliability review: {{reliability_review}}
Return APPROVE ONLY if testability >= 4 AND every high-severity risk and
critical missing case is addressed in actor_messages, lua_config_keys, or
recovery_policy. Otherwise return REVISE with at most 5 specific, actionable
comments for plugin_architect.
{LANGUAGE}
""",
        output_schema=Verdict,
        output_key="verdict",
    )

    return {
        "architect": architect,
        "qa": qa,
        "reliability": reliability,
        "lead": lead,
    }
