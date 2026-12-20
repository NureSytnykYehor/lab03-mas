"""Запуск системи з термінала зі збереженням звіту і трасування.

Приклади:
  uv run python run_cli.py "Плагін ReplayGain для FLAC і MP3..." --mode team
  uv run python run_cli.py "Плагін ReplayGain для FLAC і MP3..." --mode solo
  uv run python run_cli.py "Які тести потрібні для плагіна ReplayGain?" --mode coordinator
  uv run python run_cli.py "Плагін ReplayGain для FLAC і MP3..." --mode kb
  uv run python run_cli.py "Плагін організації файлів..." --mode hitl
"""

import argparse
import asyncio
import json
import time
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

from dotenv import load_dotenv
from google.adk import Workflow
from google.adk.runners import InMemoryRunner
from google.genai import types

load_dotenv()

APP_NAME = "plugin_spec_team"


def _extract_interrupt(event) -> tuple[str, str] | None:
    """Повертає (interrupt_id, message), якщо подія містить adk_request_input."""
    if not (event.content and event.content.parts):
        return None
    for part in event.content.parts:
        fc = getattr(part, "function_call", None)
        if fc and fc.name == "adk_request_input":
            args = fc.args or {}
            interrupt_id = fc.id or args.get("interruptId") or ""
            message = str(args.get("message") or "Потрібне підтвердження людини.")
            return interrupt_id, message
    return None


async def run_once(
    agent,
    request: str,
    human_handler: Callable[[str, str], tuple[str, str]] | None = None,
) -> dict:
    """Виконує агента або граф один раз і повертає стан, трасування і метрики."""
    from app.hitl import make_human_reply

    runner = InMemoryRunner(agent=agent, app_name=APP_NAME)
    session = await runner.session_service.create_session(
        app_name=APP_NAME, user_id="student"
    )
    trace: list[dict] = []
    calls: dict[str, int] = defaultdict(int)
    tokens: dict[str, int] = defaultdict(int)
    started = time.perf_counter()

    next_message: types.Content | None = types.Content(
        role="user", parts=[types.Part(text=request)]
    )

    while next_message is not None:
        pending_interrupt: tuple[str, str] | None = None
        async for event in runner.run_async(
            user_id="student", session_id=session.id, new_message=next_message
        ):
            text = ""
            func_calls: list[str] = []
            if event.content and event.content.parts:
                text = "".join(p.text or "" for p in event.content.parts)
                for p in event.content.parts:
                    fc = p.function_call
                    if fc is not None:
                        func_calls.append(fc.name or "")
            interrupt = _extract_interrupt(event)
            if interrupt:
                pending_interrupt = interrupt

            route = event.actions.route if event.actions else None
            from_model = (
                bool(text or func_calls)
                and event.author != "user"
                and not (isinstance(agent, Workflow) and event.author == agent.name)
            )
            if event.usage_metadata or from_model:
                calls[event.author] += 1
            if event.usage_metadata:
                tokens[event.author] += event.usage_metadata.total_token_count or 0
            node = (event.node_info.path or "") if event.node_info else ""
            trace.append(
                {
                    "t": round(time.perf_counter() - started, 2),
                    "author": event.author,
                    "node": node.split("/")[-1],
                    "route": route,
                    "tool_calls": func_calls,
                    "text": text[:300],
                }
            )

        if pending_interrupt and human_handler is not None:
            interrupt_id, prompt = pending_interrupt
            decision, note = human_handler(interrupt_id, prompt)
            next_message = make_human_reply(interrupt_id, decision, note)
        else:
            next_message = None

    session = await runner.session_service.get_session(
        app_name=APP_NAME, user_id="student", session_id=session.id
    )
    return {
        "state": dict(session.state) if session is not None else {},
        "trace": trace,
        "llm_calls": dict(calls),
        "tokens": dict(tokens),
        "seconds": round(time.perf_counter() - started, 2),
    }


def _terminal_confirm(_interrupt_id: str, prompt: str) -> tuple[str, str]:
    print(f"\n[HITL] {prompt}")
    answer = input("Рішення [approve/revise]: ").strip().lower()
    note = input("Коментар (необов'язково): ").strip()
    return (answer or "revise"), note


def main() -> None:
    from google.adk.models import Gemini

    from app.agent import MODEL, RETRY_OPTIONS, build_workflow
    from app.baseline import build_solo_agent
    from app.coordinator import build_coordinator
    from app.hitl import build_hitl_workflow
    from app.kb_researcher import build_kb_workflow
    from app.nodes import render_report

    parser = argparse.ArgumentParser()
    parser.add_argument("request", help="Опис ідеї плагіна music-manager")
    parser.add_argument(
        "--mode",
        choices=["team", "solo", "coordinator", "kb", "hitl"],
        default="team",
    )
    parser.add_argument(
        "--save-dir",
        type=Path,
        default=None,
        help="Необов'язкова директорія для збереження трасування та звіту",
    )
    args = parser.parse_args()

    model = Gemini(model=MODEL, retry_options=RETRY_OPTIONS)
    builders = {
        "team": build_workflow,
        "solo": build_solo_agent,
        "coordinator": build_coordinator,
        "kb": build_kb_workflow,
        "hitl": build_hitl_workflow,
    }
    agent = builders[args.mode](model)
    handler = _terminal_confirm if args.mode == "hitl" else None
    result = asyncio.run(run_once(agent, args.request, human_handler=handler))

    out = args.save_dir or (Path("runs") / time.strftime("%Y%m%d_%H%M%S"))
    out.mkdir(parents=True, exist_ok=True)

    if args.mode == "coordinator":
        for step in result["trace"]:
            tools = f" tools={step['tool_calls']}" if step["tool_calls"] else ""
            print(f"{step['t']:>6}s {step['author']:<22}{tools} {step['text'][:90]!r}")
        print(
            f"\n[coordinator] LLM calls: {result['llm_calls']}, "
            f"tokens: {sum(result['tokens'].values())}, time: {result['seconds']} s"
        )
        (out / "coordinator_trace.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        print(f"saved: {out}")
        return

    state = result["state"]
    if args.mode == "solo" and "solo" in state:
        state = {**state["solo"], "drafts": 1, "stop_reason": "single call"}
    report = state.get("report") or render_report(state)
    print(report)
    print(
        f"\n[{args.mode}] LLM calls: {result['llm_calls']}, "
        f"tokens: {sum(result['tokens'].values())}, time: {result['seconds']} s"
    )

    (out / f"{args.mode}_report.md").write_text(report, encoding="utf-8")
    (out / f"{args.mode}_trace.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    print(f"saved: {out}")


if __name__ == "__main__":
    main()
