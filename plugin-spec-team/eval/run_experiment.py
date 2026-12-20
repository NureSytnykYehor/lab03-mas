"""Експеримент: команда агентів проти одного агента на 5 запитах music-manager.

Запуск:
  uv run python -m eval.run_experiment
Результати:
  - eval/results.csv (таблиця автоматичних метрик)
  - eval/blind_pack.md + eval/blind_key.json (перемішані звіти для сліпої оцінки)
"""

import asyncio
import csv
import json
import random
import re
from pathlib import Path

from dotenv import load_dotenv

from app.nodes import render_report, spec_issues
from run_cli import run_once

load_dotenv()

HERE = Path(__file__).parent


def metrics(state: dict, result: dict) -> dict:
    """Детерміновані ознаки якості специфікації + вартість запуску."""
    spec = state.get("plugin_spec") or {}
    qa = state.get("qa_review") or {}
    rel = state.get("reliability_review") or {}
    risks = rel.get("risks", [])
    return {
        "formats": len(spec.get("supported_formats", [])),
        "actor_messages": len(spec.get("actor_messages", [])),
        "lua_keys": len(spec.get("lua_config_keys", [])),
        "format_issues": len(spec_issues(spec)) if spec else None,
        "testability": qa.get("testability"),
        "missing_cases": len(qa.get("missing_cases", [])),
        "test_cases": len(qa.get("test_cases", [])),
        "risks": len(risks),
        "risk_categories": len({r["category"] for r in risks if "category" in r}),
        "high_risks": sum(
            1 for r in risks if str(r.get("severity", "")).lower() == "high"
        ),
        "drafts": state.get("drafts", 1),
        "stop_reason": state.get("stop_reason", "single call"),
        "llm_calls": sum(result["llm_calls"].values()),
        "tokens": sum(result["tokens"].values()),
        "seconds": result["seconds"],
    }


def strip_decision_section(report: str) -> str:
    """Прибирає розділ '## Рішення' для чесної сліпої ручної оцінки."""
    return re.split(r"\n## Рішення\b", report, maxsplit=1)[0].strip()


async def experiment(
    team,
    solo,
    requests: list[dict],
    pause: float = 2.0,
) -> tuple[list[dict], list[dict]]:
    """Виконує обидві системи на всіх запитах і збирає метрики + анонімізовані звіти."""
    rows: list[dict] = []
    reports: list[dict] = []
    for item in requests:
        for system, agent in (("team", team), ("solo", solo)):
            result = await run_once(agent, item["request"])
            state = result["state"]
            if system == "solo":
                solo_data = state.get("solo") or {}
                state = {**solo_data, "drafts": 1, "stop_reason": "single call"}
            report = state.get("report") or render_report(state)
            rows.append({"id": item["id"], "system": system, **metrics(state, result)})
            reports.append(
                {
                    "id": item["id"],
                    "system": system,
                    "request": item["request"],
                    "report_blind": strip_decision_section(report),
                    "report_full": report,
                }
            )
            if pause > 0:
                calls_used = max(1, sum(result["llm_calls"].values()))
                await asyncio.sleep(max(pause, calls_used * 3.5))
    return rows, reports


def build_blind_pack(reports: list[dict], seed: int = 42) -> tuple[str, list[dict]]:
    """Перемішує звіти обох систем і формує пакет для сліпої оцінки (A..J)."""
    rng = random.Random(seed)
    shuffled = list(reports)
    rng.shuffle(shuffled)

    key: list[dict] = []
    blocks = ["# Сліпий пакет оцінювання (без вказівки системи та рядка «Рішення»)", ""]
    for idx, item in enumerate(shuffled, 1):
        label = f"S{idx:02d}"
        key.append({"label": label, "id": item["id"], "system": item["system"]})
        blocks += [
            "---",
            f"## Зразок {label} (запит {item['id']})",
            f"**Запит:** {item['request']}",
            "",
            item["report_blind"],
            "",
        ]
    return "\n".join(blocks), key


def main() -> None:
    from google.adk.models import Gemini

    from app.agent import MODEL, RETRY_OPTIONS, build_workflow
    from app.baseline import build_solo_agent

    model = Gemini(model=MODEL, retry_options=RETRY_OPTIONS)
    requests = json.loads((HERE / "requests.json").read_text(encoding="utf-8"))
    rows, reports = asyncio.run(
        experiment(build_workflow(model), build_solo_agent(model), requests)
    )

    with open(HERE / "results.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    blind_md, blind_key = build_blind_pack(reports)
    (HERE / "blind_pack.md").write_text(blind_md, encoding="utf-8")
    (HERE / "blind_key.json").write_text(
        json.dumps(blind_key, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (HERE / "full_reports.json").write_text(
        json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    for row in rows:
        print(row)


if __name__ == "__main__":
    main()
