"""Офлайн-тести просунутих кроків 13 (KB researcher) і 14 (HITL gate)."""

import asyncio

from google.genai import types

from app.hitl import build_hitl_workflow
from app.kb_researcher import build_kb_workflow
from run_cli import run_once
from tests.fixtures import (
    APPROVE,
    GOOD_SPEC,
    QA_OK,
    REL_HIGH_DATALOSS,
    REL_OK,
    REQUEST,
)
from tests.scripted import ScriptedLlm


def test_kb_researcher_calls_tool_and_populates_context():
    """Крок 13: окремий агент kb_researcher викликає search_knowledge і передає контекст."""
    searched_queries: list[str] = []

    def fake_search(query: str) -> str:
        searched_queries.append(query)
        return (
            '<fragment source="[[Плагіни#Інтерфейс ProcessingPlugin]]" distance="0.18">\n'
            "Плагіни реалізують трейт ProcessingPlugin і працюють як kameo-актори.\n"
            "</fragment>"
        )

    model = ScriptedLlm(
        model="scripted",
        script={
            "knowledge-base researcher": [
                types.Part(
                    function_call=types.FunctionCall(
                        name="search_knowledge",
                        args={"query": "ProcessingPlugin kameo актори"},
                    )
                ),
                "- Плагіни реалізують ProcessingPlugin як kameo-актори [[Плагіни#Інтерфейс ProcessingPlugin]].",
            ],
            "Rust plugin architect": [GOOD_SPEC],
            "QA engineer": [QA_OK],
            "reliability and data-safety engineer": [REL_OK],
            "lead architect": [APPROVE],
        },
    )
    result = asyncio.run(
        run_once(build_kb_workflow(model, search_fn=fake_search), REQUEST)
    )
    assert searched_queries == ["ProcessingPlugin kameo актори"]
    assert "[[Плагіни#Інтерфейс ProcessingPlugin]]" in result["state"]["kb_context"]
    assert "## Контекст із бази знань `music-manager`" in result["state"]["report"]
    assert result["state"]["stop_reason"] == "approved"


def test_hitl_gate_pauses_and_approves_high_data_loss():
    """Крок 14: при HIGH Data Loss граф запитує людину і публікує після approve."""
    prompts_seen: list[str] = []

    def approve_human(_interrupt_id: str, prompt: str) -> tuple[str, str]:
        prompts_seen.append(prompt)
        return "approve", "Атомарний rename перевірено."

    model = ScriptedLlm(
        model="scripted",
        script={
            "Rust plugin architect": [GOOD_SPEC],
            "QA engineer": [QA_OK],
            "reliability and data-safety engineer": [REL_HIGH_DATALOSS],
            "lead architect": [APPROVE],
        },
    )
    result = asyncio.run(
        run_once(build_hitl_workflow(model), REQUEST, human_handler=approve_human)
    )
    assert len(prompts_seen) == 1
    assert "Data Loss" in prompts_seen[0]
    assert result["state"]["stop_reason"] == "approved_by_human"
    assert "## Підтвердження людини (HITL)" in result["state"]["report"]


def test_hitl_gate_sends_back_for_revision_on_human_reject():
    """Крок 14: відхилення людиною повертає специфікацію на доопрацювання до architect."""
    decisions = iter([("revise", "Додай резервну копію перед записом тегів.")])

    def human_handler(_interrupt_id: str, _prompt: str) -> tuple[str, str]:
        return next(decisions)

    model = ScriptedLlm(
        model="scripted",
        script={
            "Rust plugin architect": [GOOD_SPEC, GOOD_SPEC],
            "QA engineer": [QA_OK],
            "reliability and data-safety engineer": [REL_HIGH_DATALOSS, REL_OK],
            "lead architect": [APPROVE],
        },
    )
    result = asyncio.run(
        run_once(build_hitl_workflow(model), REQUEST, human_handler=human_handler)
    )
    assert result["state"]["drafts"] == 2
    assert result["state"]["stop_reason"] == "approved"
    assert model.calls.count("Rust plugin architect") == 2
