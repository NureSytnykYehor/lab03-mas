"""Офлайн-тести оркестрації графа Workflow і експерименту на ScriptedLlm."""

import asyncio

from app.agent import build_workflow
from app.baseline import build_solo_agent
from app.nodes import MAX_DRAFTS, MAX_REQUEST_CHARS
from eval.run_experiment import build_blind_pack, experiment
from run_cli import run_once
from tests.fixtures import APPROVE, GOOD_SPEC, QA_OK, REL_OK, REQUEST, REVISE
from tests.scripted import ScriptedLlm


def _run_workflow(script: dict[str, list], request: str = REQUEST):
    model = ScriptedLlm(model="scripted", script=script)
    result = asyncio.run(run_once(build_workflow(model), request))
    return result, model


def test_approved_on_first_round():
    """Щасливий шлях: паралельні рецензенти + схвалення з першої чернетки."""
    result, model = _run_workflow(
        {
            "Rust plugin architect": [GOOD_SPEC],
            "QA engineer": [QA_OK],
            "reliability and data-safety engineer": [REL_OK],
            "lead architect": [APPROVE],
        }
    )
    state = result["state"]
    assert state["stop_reason"] == "approved"
    assert state["drafts"] == 1
    assert "## Ризики надійності та безпеки даних" in state["report"]
    assert sorted(model.calls) == [
        "QA engineer",
        "Rust plugin architect",
        "lead architect",
        "reliability and data-safety engineer",
    ]


def test_revise_loop_then_approve():
    """Цикл доопрацювання: REVISE повертає до plugin_architect, друга ітерація APPROVE."""
    result, model = _run_workflow(
        {
            "Rust plugin architect": [GOOD_SPEC, GOOD_SPEC],
            "QA engineer": [QA_OK],
            "reliability and data-safety engineer": [REL_OK],
            "lead architect": [REVISE, APPROVE],
        }
    )
    assert result["state"]["drafts"] == 2
    assert result["state"]["stop_reason"] == "approved"
    assert model.calls.count("Rust plugin architect") == 2
    assert model.calls.count("lead architect") == 2


def test_loop_is_bounded():
    """Межа циклу: якщо критик завжди повертає REVISE, граф зупиняється на MAX_DRAFTS."""
    result, model = _run_workflow(
        {
            "Rust plugin architect": [GOOD_SPEC],
            "QA engineer": [QA_OK],
            "reliability and data-safety engineer": [REL_OK],
            "lead architect": [REVISE],
        }
    )
    assert result["state"]["stop_reason"] == "max_drafts"
    assert result["state"]["drafts"] == MAX_DRAFTS
    assert model.calls.count("lead architect") == MAX_DRAFTS


def test_bad_spec_goes_back_without_reviewers():
    """Детермінований guardrail spec_check повертає невалідну чернетку до рецензентів."""
    bad = {**GOOD_SPEC, "plugin_name": "BadName", "actor_messages": ["NoArrow"]}
    result, model = _run_workflow(
        {
            "Rust plugin architect": [bad, GOOD_SPEC],
            "QA engineer": [QA_OK],
            "reliability and data-safety engineer": [REL_OK],
            "lead architect": [APPROVE],
        }
    )
    assert model.calls[:2] == ["Rust plugin architect", "Rust plugin architect"]
    assert model.calls.count("QA engineer") == 1
    assert model.calls.count("reliability and data-safety engineer") == 1
    assert result["state"]["stop_reason"] == "approved"
    assert result["state"]["drafts"] == 2


def test_short_request_is_rejected_without_llm():
    """Некоректний короткий запит відхиляється intake без жодного виклику LLM."""
    result, model = _run_workflow({}, request="плагін")
    assert model.calls == []
    assert any("Запит відхилено" in step["text"] for step in result["trace"])


def test_overlong_request_is_rejected_without_llm():
    """Надто довгий запит відхиляється intake без жодного виклику LLM."""
    result, model = _run_workflow({}, request="а" * (MAX_REQUEST_CHARS + 10))
    assert model.calls == []
    assert any("Запит відхилено" in step["text"] for step in result["trace"])


def test_experiment_and_blind_pack_offline():
    """Перевіряє скрипт експерименту і сліпого пакування на підмінній моделі."""
    solo_payload = {
        "plugin_spec": GOOD_SPEC,
        "qa_review": QA_OK,
        "reliability_review": REL_OK,
    }
    model = ScriptedLlm(
        model="scripted",
        script={
            "whole Rust software team": [solo_payload],
            "Rust plugin architect": [GOOD_SPEC],
            "QA engineer": [QA_OK],
            "reliability and data-safety engineer": [REL_OK],
            "lead architect": [APPROVE],
        },
    )
    rows, reports = asyncio.run(
        experiment(
            build_workflow(model),
            build_solo_agent(model),
            [{"id": "R1", "request": REQUEST}],
            pause=0.0,
        )
    )
    assert len(rows) == 2
    by_sys = {r["system"]: r for r in rows}
    assert by_sys["team"]["llm_calls"] == 4
    assert by_sys["solo"]["llm_calls"] == 1
    assert by_sys["team"]["format_issues"] == 0
    assert by_sys["solo"]["format_issues"] == 0

    blind_md, key = build_blind_pack(reports, seed=1)
    assert "## Рішення" not in blind_md
    assert len(key) == 2
