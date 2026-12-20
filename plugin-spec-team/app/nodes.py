"""Детерміновані вузли графа: валідація, маршрутизація і формування звіту без LLM."""

import re

from google.adk import Context, Event

MAX_DRAFTS = 3
MAX_REQUEST_CHARS = 2000
MIN_REQUEST_CHARS = 15

SNAKE_CASE = re.compile(r"^[a-z][a-z0-9_]{2,40}$")
LUA_KEY_PREFIX = re.compile(r"^[a-z][a-z0-9_]{1,40}\b")

VALID_STAGES = frozenset(
    {"ingest", "identify", "enrich", "normalize", "export", "organize"}
)
VALID_FORMATS = frozenset(
    {
        "FLAC",
        "MP3",
        "OGG",
        "OPUS",
        "M4A",
        "WAV",
        "ALAC",
        "AAC",
        "APE",
        "WV",
        "AIFF",
        "ALL",
    }
)


def as_text(node_input) -> str:
    """Перетворює перше повідомлення графа (types.Content або рядок) у текст."""
    if hasattr(node_input, "parts"):
        return "".join(p.text or "" for p in node_input.parts or [])
    return str(node_input or "")


def intake(ctx: Context, node_input) -> Event:
    """Перевіряє вхідний запит і ініціалізує службові ключі стану сесії."""
    text = as_text(node_input).strip()
    ctx.state["drafts"] = 0
    ctx.state["feedback"] = ""
    ctx.state["format_issues"] = []
    ctx.state.setdefault("kb_context", "")
    if len(text) < MIN_REQUEST_CHARS:
        return Event(
            route="reject",
            output=(
                f"Опишіть ідею плагіна докладніше "
                f"(щонайменше {MIN_REQUEST_CHARS} символів)."
            ),
        )
    if len(text) > MAX_REQUEST_CHARS:
        return Event(
            route="reject",
            output=(
                f"Запит довший за {MAX_REQUEST_CHARS} символів; "
                f"скоротіть його до ключових вимог."
            ),
        )
    ctx.state["request"] = text
    return Event(route="ok", output=text)


def spec_issues(spec: dict) -> list[str]:
    """Формальні архітектурні вимоги до PluginSpec, які перевіряє код."""
    issues: list[str] = []
    name = str(spec.get("plugin_name") or "").strip()
    if not SNAKE_CASE.match(name):
        issues.append(
            f"plugin_name '{name}' має бути в snake_case (3-41 символ a-z, 0-9, _)."
        )

    stage = str(spec.get("pipeline_stage") or "").strip()
    if stage not in VALID_STAGES:
        issues.append(
            f"pipeline_stage '{stage}' поза дозволеними: {sorted(VALID_STAGES)}."
        )

    formats = spec.get("supported_formats") or []
    if not 1 <= len(formats) <= 6:
        issues.append(f"Потрібно 1-6 аудіоформатів, отримано {len(formats)}.")
    bad_formats = [f for f in formats if str(f).upper() not in VALID_FORMATS]
    if bad_formats:
        issues.append(f"Невідомі аудіоформати: {', '.join(map(str, bad_formats))}.")

    messages = spec.get("actor_messages") or []
    if not 2 <= len(messages) <= 6:
        issues.append(f"Потрібно 2-6 повідомлень актора, отримано {len(messages)}.")
    for idx, msg in enumerate(messages, 1):
        if "->" not in str(msg):
            issues.append(
                f"Повідомлення актора {idx} не містить контракту 'Вхід -> Вихід'."
            )

    lua_keys = spec.get("lua_config_keys") or []
    if not 2 <= len(lua_keys) <= 6:
        issues.append(
            f"Потрібно 2-6 ключів Lua-конфігурації, отримано {len(lua_keys)}."
        )
    for idx, key in enumerate(lua_keys, 1):
        if not LUA_KEY_PREFIX.match(str(key).strip()):
            issues.append(
                f"Ключ Lua-конфігурації {idx} має починатися з ідентифікатора snake_case."
            )

    for field in ("summary", "recovery_policy"):
        if len(str(spec.get(field) or "").strip()) < 15:
            issues.append(f"Поле {field} занадто коротке (менше 15 символів).")

    return issues


def spec_check(ctx: Context, node_input) -> Event:
    """Guardrail після plugin_architect: повертає невалідну чернетку без рецензентів."""
    ctx.state["drafts"] = ctx.state.get("drafts", 0) + 1
    issues = spec_issues(node_input or {})
    if issues and ctx.state["drafts"] < MAX_DRAFTS:
        ctx.state["feedback"] = "Виправ формат специфікації: " + " ".join(issues)
        return Event(route="fix", output=issues)
    ctx.state["format_issues"] = issues
    return Event(route="ok", output=node_input)


def gate(ctx: Context, node_input) -> Event:
    """Перевіряє рішення lead_reviewer і контролює верхню межу ітерацій MAX_DRAFTS."""
    verdict = node_input or {}
    if verdict.get("decision") == "APPROVE":
        ctx.state["stop_reason"] = "approved"
        return Event(route="publish", output=verdict)
    if ctx.state.get("drafts", 0) >= MAX_DRAFTS:
        ctx.state["stop_reason"] = "max_drafts"
        return Event(route="publish", output=verdict)
    ctx.state["feedback"] = "; ".join(verdict.get("comments", []))
    return Event(route="revise", output=verdict)


def render_report(state: dict) -> str:
    """Детерміновано формує підсумкову Markdown-специфікацію зі стану сесії."""
    spec = state.get("plugin_spec") or {}
    qa = state.get("qa_review") or {}
    rel = state.get("reliability_review") or {}
    verdict = state.get("verdict") or {}

    title = spec.get("title") or spec.get("plugin_name") or "Специфікація плагіна"
    formats = ", ".join(spec.get("supported_formats", [])) or "—"

    lines = [
        f"# {title} (`{spec.get('plugin_name', 'unnamed_plugin')}`)",
        "",
        f"**Етап конвеєра:** `{spec.get('pipeline_stage', '?')}` | "
        f"**Формати:** {formats}",
        "",
        str(spec.get("summary", "")),
        "",
        "## Контракт актора (`kameo`)",
        *[f"- `{m}`" for m in spec.get("actor_messages", [])],
        "",
        "## Конфігурація Lua (`config.lua`)",
        *[f"- `{k}`" for k in spec.get("lua_config_keys", [])],
        "",
        "## Відновлення після збою (SQLite WAL)",
        str(spec.get("recovery_policy", "")),
        "",
        "## Припущення та відкриті питання",
        *([f"- {a}" for a in spec.get("assumptions", [])] or ["- Немає."]),
        "",
        f"## План тестування (тестованість {qa.get('testability', '?')}/5)",
        *[f"- {tc}" for tc in qa.get("test_cases", [])],
    ]
    if qa.get("missing_cases"):
        lines += [
            "",
            "### Пропущені граничні випадки",
            *[f"- {mc}" for mc in qa["missing_cases"]],
        ]

    lines += [
        "",
        "## Ризики надійності та безпеки даних",
        *[
            f"- **[{r['severity'].upper()}] {r['category']}**: "
            f"{r['description']} -> {r['mitigation']}"
            for r in rel.get("risks", [])
        ],
    ]

    if state.get("kb_context"):
        lines += [
            "",
            "## Контекст із бази знань `music-manager`",
            str(state["kb_context"]),
        ]

    if state.get("human_decision"):
        lines += [
            "",
            "## Підтвердження людини (HITL)",
            str(state["human_decision"]),
        ]

    lines += [
        "",
        "## Рішення",
        f"{verdict.get('decision', '?')} після {state.get('drafts', 0)} чернеток "
        f"(причина зупинки: {state.get('stop_reason', '?')}).",
    ]
    if verdict.get("decision") != "APPROVE" and verdict.get("comments"):
        lines += [
            "",
            "Невиконані зауваження:",
            *[f"- {c}" for c in verdict["comments"]],
        ]
    if state.get("format_issues"):
        lines += [
            "",
            "Порушення формату:",
            *[f"- {i}" for i in state["format_issues"]],
        ]
    return "\n".join(lines)


def publish(ctx: Context, node_input) -> Event:
    """Публікує підсумкову специфікацію у стан сесії та повертає її користувачу."""
    report = render_report(ctx.state.to_dict())
    ctx.state["report"] = report
    return Event(message=report, output=report)


def reject(ctx: Context, node_input) -> Event:
    """Завершує обробку некоректного запиту без викликів LLM."""
    return Event(message=f"Запит відхилено: {node_input}", output=None)
