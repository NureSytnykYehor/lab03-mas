"""Просунутий крок 12: порівняння координатора (sub_agents) і графа на 3 запитах × 3 повтори.

Запуск:
  uv run python -m eval.run_coordinator_eval -> eval/coordinator_results.json
"""

import asyncio
import json
from pathlib import Path

from dotenv import load_dotenv

from run_cli import run_once

load_dotenv()

HERE = Path(__file__).parent

COORDINATOR_QUERIES = [
    {
        "id": "C1",
        "scope": "лише тестування",
        "request": (
            "Які граничні тест-кейси потрібні для плагіна ReplayGain у music-manager "
            "(пошкоджені файли FLAC/MP3, ідемпотентність, відсутні теги)?"
        ),
    },
    {
        "id": "C2",
        "scope": "тестування + надійність",
        "request": (
            "Які ризики втрати даних при збої живлення і які тест-кейси потрібні "
            "для плагіна перейменування та організації файлів музичної бібліотеки?"
        ),
    },
    {
        "id": "C3",
        "scope": "повне проєктування (усі 3 ролі)",
        "request": (
            "Спроєктуй плагін завантаження текстів пісень з LRCLIB для music-manager: "
            "контракт актора kameo, конфігурація Lua, тест-кейси та ризики зовнішнього API."
        ),
    },
]

EXPERT_NAMES = {"architecture_expert", "testing_expert", "reliability_expert"}


async def run_comparison(model, repeats: int = 3, pause: float = 2.0) -> dict:
    from app.agent import build_workflow
    from app.coordinator import build_coordinator

    coord_runs: list[dict] = []
    graph_runs: list[dict] = []

    for q in COORDINATOR_QUERIES:
        for rep in range(1, repeats + 1):
            coord = build_coordinator(model)
            res = await run_once(coord, q["request"])
            called_experts = sorted(
                {s["author"] for s in res["trace"] if s["author"] in EXPERT_NAMES}
            )
            coord_runs.append(
                {
                    "id": q["id"],
                    "scope": q["scope"],
                    "repeat": rep,
                    "experts_called": called_experts,
                    "llm_calls": sum(res["llm_calls"].values()),
                    "calls_by_author": res["llm_calls"],
                    "tokens": sum(res["tokens"].values()),
                    "seconds": res["seconds"],
                }
            )
            if pause > 0:
                calls_used = max(1, sum(res["llm_calls"].values()))
                await asyncio.sleep(max(pause, calls_used * 3.5))

        wf = build_workflow(model)
        gres = await run_once(wf, q["request"])
        graph_runs.append(
            {
                "id": q["id"],
                "scope": q["scope"],
                "drafts": gres["state"].get("drafts"),
                "stop_reason": gres["state"].get("stop_reason"),
                "llm_calls": sum(gres["llm_calls"].values()),
                "calls_by_author": gres["llm_calls"],
                "tokens": sum(gres["tokens"].values()),
                "seconds": gres["seconds"],
            }
        )
        if pause > 0:
            calls_used = max(1, sum(gres["llm_calls"].values()))
            await asyncio.sleep(max(pause, calls_used * 3.5))

    return {"coordinator": coord_runs, "graph": graph_runs}


def main() -> None:
    from google.adk.models import Gemini

    from app.agent import MODEL, RETRY_OPTIONS

    model = Gemini(model=MODEL, retry_options=RETRY_OPTIONS)
    data = asyncio.run(run_comparison(model, repeats=3, pause=2.0))
    out_path = HERE / "coordinator_results.json"
    out_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("Coordinator runs:")
    for r in data["coordinator"]:
        print(
            f"  {r['id']} #{r['repeat']}: experts={r['experts_called']} "
            f"calls={r['llm_calls']} tokens={r['tokens']} time={r['seconds']}s"
        )
    print("Graph runs:")
    for g in data["graph"]:
        print(
            f"  {g['id']}: drafts={g['drafts']} stop={g['stop_reason']} "
            f"calls={g['llm_calls']} tokens={g['tokens']} time={g['seconds']}s"
        )


if __name__ == "__main__":
    main()
