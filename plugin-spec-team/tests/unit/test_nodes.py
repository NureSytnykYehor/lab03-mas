"""Модульні тести детермінованих вузлів і функцій перевірки формату."""

from google.genai import types

from app.nodes import as_text, render_report, spec_issues
from tests.fixtures import APPROVE, GOOD_SPEC, QA_OK, REL_OK


def test_as_text_handles_content_and_string():
    content = types.Content(
        role="user", parts=[types.Part(text="Плагін "), types.Part(text="ReplayGain")]
    )
    assert as_text(content) == "Плагін ReplayGain"
    assert as_text("рядок") == "рядок"
    assert as_text(None) == ""


def test_spec_issues_accepts_valid_spec():
    assert spec_issues(GOOD_SPEC) == []


def test_spec_issues_catches_invalid_fields():
    bad = {
        **GOOD_SPEC,
        "plugin_name": "ReplayGainPlugin",  # не snake_case
        "pipeline_stage": "unknown_stage",
        "supported_formats": ["FLAC", "EXE"],
        "actor_messages": ["OnlyOneWithoutArrow"],
        "lua_config_keys": ["BadKey: не snake_case"],
        "recovery_policy": "коротко",
    }
    issues = spec_issues(bad)
    assert any("snake_case" in i for i in issues)
    assert any("pipeline_stage" in i for i in issues)
    assert any("EXE" in i for i in issues)
    assert any("2-6 повідомлень" in i for i in issues)
    assert any("Вхід -> Вихід" in i for i in issues)
    assert any("2-6 ключів" in i for i in issues)
    assert any("recovery_policy" in i for i in issues)


def test_render_report_contains_all_sections():
    state = {
        "plugin_spec": GOOD_SPEC,
        "qa_review": QA_OK,
        "reliability_review": REL_OK,
        "verdict": APPROVE,
        "drafts": 1,
        "stop_reason": "approved",
        "kb_context": "- Координатор працює на акторах kameo [[Модель акторів#Чому kameo]].",
    }
    md = render_report(state)
    assert "# Аналізатор гучності ReplayGain (EBU R128) (`replaygain_analyzer`)" in md
    assert "## Контракт актора (`kameo`)" in md
    assert "## Конфігурація Lua (`config.lua`)" in md
    assert "## Відновлення після збою (SQLite WAL)" in md
    assert "## План тестування (тестованість 5/5)" in md
    assert "## Ризики надійності та безпеки даних" in md
    assert "## Контекст із бази знань `music-manager`" in md
    assert "APPROVE після 1 чернеток (причина зупинки: approved)." in md
