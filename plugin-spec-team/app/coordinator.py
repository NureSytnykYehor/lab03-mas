"""Просунутий крок 12: координатор з експертами у режимі single_turn.

На відміну від графа Workflow, маршрут і перелік залучених експертів
обирає сама LLM під час виконання.
"""

from google.adk import Agent
from google.adk.models.base_llm import BaseLlm

from .agents import LANGUAGE


def build_coordinator(model: BaseLlm | str) -> Agent:
    """Створює LLM-координатора з трьома підлеглими експертами (single_turn)."""

    def expert(name: str, description: str, focus: str) -> Agent:
        return Agent(
            name=name,
            model=model,
            description=description,
            mode="single_turn",
            disallow_transfer_to_parent=True,
            disallow_transfer_to_peers=True,
            instruction=(
                f"You are a {focus} for the music-manager audio library "
                f"system (Rust, kameo actors, ProcessingPlugin, Lua config, "
                f"SQLite WAL, lofty). Answer the delegated request concretely "
                f"in at most 8 bullet points. {LANGUAGE}"
            ),
        )

    experts = [
        expert(
            "architecture_expert",
            "Designs ProcessingPlugin architecture, kameo actor messages, and Lua config.",
            "Rust plugin architect",
        ),
        expert(
            "testing_expert",
            "Designs test cases, boundary conditions, and idempotency checks for audio plugins.",
            "QA test engineer",
        ),
        expert(
            "reliability_expert",
            "Analyzes data loss, crash recovery (SQLite WAL), concurrency, and external API risks.",
            "reliability and data-safety engineer",
        ),
    ]

    return Agent(
        name="coordinator",
        model=model,
        description="Delegates music-manager plugin questions to relevant experts.",
        instruction=f"""
You coordinate a team of music-manager experts: architecture_expert,
testing_expert, reliability_expert.
For the user's request, call ONLY the experts whose competence is needed,
pass each of them a focused request, then merge their answers into one
consistent reply. Do not answer expert questions yourself. Call each expert
at most once.
{LANGUAGE}
""",
        sub_agents=experts,
    )
