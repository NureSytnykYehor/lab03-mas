"""Просунутий крок 13: підключення бази знань із ЛР 2 через агента-дослідника.

У Google ADK агент із output_schema не може одночасно викликати інструменти,
тому пошук виконує окремий агент kb_researcher з інструментом search_knowledge,
записуючи стислу довідку у стан сесії (output_key='kb_context'). Далі
plugin_architect читає її через шаблон {kb_context?}.
"""

import os
import subprocess
from collections.abc import Callable
from pathlib import Path

from google.adk import Agent, Workflow
from google.adk.models.base_llm import BaseLlm
from google.adk.workflow import JoinNode

from .agents import LANGUAGE, build_agents
from .nodes import gate, intake, publish, reject, spec_check

DEFAULT_KB_AGENT_DIR = Path("/home/pencelheimer/ai-agents/lab02-knowledge/kb-agent")


def make_lab2_search_fn(
    kb_agent_dir: Path | str | None = None,
) -> Callable[[str], str]:
    """Повертає функцію search_knowledge, що звертається до індексу Chroma з ЛР 2."""
    base_dir = Path(
        kb_agent_dir or os.getenv("LAB2_KB_AGENT_DIR") or DEFAULT_KB_AGENT_DIR
    ).expanduser()

    def search_knowledge(query: str) -> str:
        """Шукає факти про архітектуру music-manager у базі знань ЛР 2 (Chroma + Obsidian).

        Args:
            query: пошуковий запит українською або англійською про music-manager.
        """
        venv_python = base_dir / ".venv" / "bin" / "python"
        if not venv_python.is_file():
            return (
                "NOT_FOUND: Lab 2 kb-agent environment is not configured at "
                f"{base_dir}."
            )
        snippet = (
            "import sys; from kb.tools import build_tools; "
            "print(build_tools().search_knowledge(sys.argv[1]))"
        )
        proc = subprocess.run(
            [str(venv_python), "-c", snippet, query],
            cwd=str(base_dir),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout).strip()[:300]
            return f"ERROR: search_knowledge failed: {err}"
        return proc.stdout.strip() or "NOT_FOUND"

    return search_knowledge


def build_kb_researcher(
    model: BaseLlm | str,
    search_fn: Callable[[str], str],
) -> Agent:
    """Створює агента-дослідника без output_schema, який викликає search_knowledge."""

    def search_knowledge(query: str) -> str:
        """Шукає факти про архітектуру music-manager у базі знань ЛР 2.

        Args:
            query: пошуковий запит про music-manager.
        """
        return search_fn(query)

    return Agent(
        name="kb_researcher",
        model=model,
        description=(
            "Searches the Lab 2 music-manager Obsidian/Chroma knowledge base "
            "for existing architecture facts before plugin design."
        ),
        instruction=f"""
You are a knowledge-base researcher for the music-manager project.
Before the plugin architect starts designing, call the search_knowledge tool
(1-2 focused queries) to retrieve relevant architectural facts about
music-manager (ProcessingPlugin, kameo actors, coordinator, Lua config,
SQLite WAL, metadata/lofty).
Summarize ONLY verified facts returned by search_knowledge in 4-8 concise
bullet points with [[Note#Section]] citations. If nothing is found, state
that explicitly. Do not invent facts and do not design the plugin yourself.
{LANGUAGE}
""",
        tools=[search_knowledge],
        output_key="kb_context",
    )


def build_kb_workflow(
    model: BaseLlm | str,
    search_fn: Callable[[str], str] | None = None,
) -> Workflow:
    """Граф команди проєктування з попереднім вузлом дослідження бази знань ЛР 2."""
    researcher = build_kb_researcher(model, search_fn or make_lab2_search_fn())
    a = build_agents(model)
    reviews = JoinNode(name="reviews")
    return Workflow(
        name="plugin_spec_team_kb",
        max_concurrency=2,
        edges=[
            ("START", intake),
            (intake, {"ok": researcher, "reject": reject}),
            (researcher, a["architect"]),
            (a["architect"], spec_check),
            (
                spec_check,
                {"ok": (a["qa"], a["reliability"]), "fix": a["architect"]},
            ),
            (a["qa"], reviews),
            (a["reliability"], reviews),
            (reviews, a["lead"], gate),
            (gate, {"revise": a["architect"], "publish": publish}),
        ],
    )
