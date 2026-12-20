"""Мультиагентна система «Команда проєктування плагінів music-manager» на ADK 2.x."""

import os

from dotenv import load_dotenv
from google.adk import Workflow
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.models.base_llm import BaseLlm
from google.adk.workflow import JoinNode
from google.genai import types

from .agents import build_agents
from .nodes import gate, intake, publish, reject, spec_check

load_dotenv()

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


def build_workflow(model: BaseLlm | str) -> Workflow:
    """Будує графовий робочий процес команди проєктування плагінів."""
    a = build_agents(model)
    reviews = JoinNode(name="reviews")
    return Workflow(
        name="plugin_spec_team",
        max_concurrency=2,
        edges=[
            ("START", intake),
            (intake, {"ok": a["architect"], "reject": reject}),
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


RETRY_OPTIONS = types.HttpRetryOptions(
    attempts=8,
    initial_delay=4.0,
    max_delay=35.0,
    exp_base=2.0,
)

root_agent = build_workflow(Gemini(model=MODEL, retry_options=RETRY_OPTIONS))

app = App(root_agent=root_agent, name="app")
