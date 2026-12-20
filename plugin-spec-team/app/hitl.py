"""Просунутий крок 14: людина в циклі (HITL) для ризикових специфікацій.

Якщо reliability_reviewer виявив ризик категорії Data Loss рівня high,
вузол hitl_gate призупиняє граф через ADK RequestInput і очікує явного
підтвердження людини (approve або revise) перед публікацією специфікації.
"""

from google.adk import Context, Event, Workflow
from google.adk.events.request_input import RequestInput
from google.adk.models.base_llm import BaseLlm
from google.adk.workflow import FunctionNode, JoinNode
from google.genai import types

from .agents import build_agents
from .nodes import MAX_DRAFTS, intake, publish, reject, spec_check

HITL_INTERRUPT_PREFIX = "hitl_data_loss"
REQUEST_INPUT_NAME = "adk_request_input"


def high_data_loss_risks(state: dict) -> list[dict]:
    """Повертає перелік ризиків категорії Data Loss з рівнем critical/high."""
    rel = state.get("reliability_review") or {}
    return [
        r
        for r in rel.get("risks", [])
        if r.get("category") == "Data Loss"
        and str(r.get("severity", "")).lower() == "high"
    ]


def make_human_reply(interrupt_id: str, decision: str, note: str = "") -> types.Content:
    """Формує повідомлення користувача для відновлення призупиненого графа ADK."""
    return types.Content(
        role="user",
        parts=[
            types.Part(
                function_response=types.FunctionResponse(
                    id=interrupt_id,
                    name=REQUEST_INPUT_NAME,
                    response={"decision": decision, "note": note},
                )
            )
        ],
    )


def hitl_gate(ctx: Context, node_input) -> Event | RequestInput:
    """Вузол рішення із запитом підтвердження людини при HIGH Data Loss ризику."""
    verdict = node_input or {}
    drafts = ctx.state.get("drafts", 0)
    risks = high_data_loss_risks(ctx.state.to_dict())

    wants_publish = verdict.get("decision") == "APPROVE" or drafts >= MAX_DRAFTS
    if not wants_publish:
        ctx.state["feedback"] = "; ".join(verdict.get("comments", []))
        return Event(route="revise", output=verdict)

    if not risks:
        ctx.state["stop_reason"] = (
            "approved" if verdict.get("decision") == "APPROVE" else "max_drafts"
        )
        return Event(route="publish", output=verdict)

    interrupt_id = f"{HITL_INTERRUPT_PREFIX}_{drafts}"
    response = ctx.resume_inputs.get(interrupt_id)
    if response is None:
        summary = "; ".join(r.get("description", "") for r in risks)
        return RequestInput(
            interrupt_id=interrupt_id,
            message=(
                f"Виявлено ризик Data Loss (HIGH): {summary}. "
                "Підтвердьте публікацію ('approve') або поверніть на доопрацювання ('revise')."
            ),
            payload={"draft": drafts, "risks": risks},
        )

    if isinstance(response, dict):
        decision = str(response.get("decision", "")).strip().lower()
        note = str(response.get("note", "")).strip()
    else:
        decision = str(response).strip().lower()
        note = ""

    if decision in {"approve", "approved", "yes", "y", "true"}:
        ctx.state["human_decision"] = (
            f"Підтверджено людиною попри ризик Data Loss (HIGH). {note}".strip()
        )
        ctx.state["stop_reason"] = "approved_by_human"
        return Event(route="publish", output=verdict)

    extra = (
        note
        or "Посилити гарантії атомарності та резервного копіювання проти Data Loss."
    )
    ctx.state["human_decision"] = f"Відхилено людиною: {extra}"
    if drafts >= MAX_DRAFTS:
        ctx.state["stop_reason"] = "rejected_by_human"
        return Event(route="publish", output=verdict)
    ctx.state["feedback"] = f"Зауваження людини (Data Loss): {extra}"
    return Event(route="revise", output=verdict)


def build_hitl_workflow(model: BaseLlm | str) -> Workflow:
    """Граф із вузлом підтвердження людини для специфікацій із ризиком Data Loss."""
    a = build_agents(model)
    reviews = JoinNode(name="reviews")
    hitl_node = FunctionNode(
        func=hitl_gate,
        name="hitl_gate",
        rerun_on_resume=True,
    )
    return Workflow(
        name="plugin_spec_team_hitl",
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
            (reviews, a["lead"], hitl_node),
            (hitl_node, {"revise": a["architect"], "publish": publish}),
        ],
    )
