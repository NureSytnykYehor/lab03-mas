# lab03-mas — Мультиагентна система `plugin-spec-team` на Google ADK 2.x

Лабораторна робота № 3 з курсу «Штучний інтелект у програмній інженерії» (ХНУРЕ, гр. ПЗПІ-23-2, Ситник Є. С.).

## Призначення

**`plugin-spec-team`** — мультиагентна система проєктування специфікацій плагінів обробки для конвеєра `music-manager` (кваліфікаційна робота «Система автоматизованого керування музичною бібліотекою з конвеєром плагінів обробки», коміт `92446d9`).

Система побудована на графовому робочому процесі **Google ADK 2.x (`Workflow`)** із:
- 4 спеціалізованими LLM-агентами (`plugin_architect`, `qa_engineer`, `reliability_reviewer`, `lead_reviewer`), кожен із Pydantic `output_schema` та `output_key`;
- паралельним розгалуженням `qa_engineer` і `reliability_reviewer` зі збиранням через `JoinNode(name="reviews")` (`max_concurrency=2`);
- обмеженим циклом доопрацювання `gate -> plugin_architect` (`MAX_DRAFTS = 3`);
- детермінованими вузлами контролю без LLM (`intake`, `spec_check`, `gate`, `publish`, `reject`);
- базовою лінією з одним агентом (`app/baseline.py`) та експериментом на 5 запитах (`eval/run_experiment.py`);
- просунутими розширеннями:
  - **Крок 12:** LLM-координатор з експертами у режимі `single_turn` (`app/coordinator.py`, `eval/run_coordinator_eval.py`);
  - **Крок 13:** підключення бази знань із ЛР 2 через агента-дослідника `kb_researcher` з інструментом `search_knowledge` (`app/kb_researcher.py`);
  - **Крок 14:** людина в циклі (HITL) на основі ADK `RequestInput` при виявленні ризику `Data Loss` рівня `high` (`app/hitl.py`).

## Структура репозиторію

```text
lab03-mas/
├── REPORT.md                    # Повний звіт за структурою підрозділу 1.5 МВ
├── MAS-CARD.md                  # Паспорт мультиагентної системи v1.0.0
├── README.md
├── docs/
│   ├── screenshots/             # Знімки ADK Playground і термінала
│   └── traces/                  # Збережені трасування справжніх запусків
└── plugin-spec-team/            # Проєкт Google ADK 2.x
    ├── app/
    │   ├── schemas.py           # Контракти Pydantic
    │   ├── agents.py            # 4 LLM-агенти (build_agents)
    │   ├── nodes.py             # Детерміновані вузли й рендер звіту
    │   ├── agent.py             # Граф Workflow (build_workflow) і App
    │   ├── baseline.py          # Базова лінія: один агент
    │   ├── coordinator.py       # Крок 12: координатор із sub_agents
    │   ├── kb_researcher.py     # Крок 13: агент-дослідник бази знань ЛР 2
    │   └── hitl.py              # Крок 14: вузол підтвердження людини (RequestInput)
    ├── eval/
    │   ├── requests.json        # 5 запитів для експерименту
    │   ├── run_experiment.py    # Порівняння team vs solo + сліпий пакет
    │   └── run_coordinator_eval.py
    ├── tests/
    │   ├── scripted.py          # Підмінна модель ScriptedLlm (без API)
    │   ├── fixtures.py          # Фікстури music-manager
    │   └── unit/                # 15 офлайн-тестів
    └── run_cli.py               # Запуск із термінала (--mode team|solo|coordinator|kb|hitl)
```

## Швидкий старт

```bash
cd plugin-spec-team
cp .env.example .env   # впишіть власний GEMINI_API_KEY
agents-cli install

# Офлайн-тести і лінтер (без ключа і мережі)
uv run pytest -v tests/unit
agents-cli lint

# Запуск у терміналі
uv run python run_cli.py "Плагін ReplayGain (EBU R128) для FLAC і MP3" --mode team
uv run python run_cli.py "Плагін ReplayGain (EBU R128) для FLAC і MP3" --mode solo
uv run python run_cli.py "Які тести потрібні для плагіна ReplayGain?" --mode coordinator
uv run python run_cli.py "Плагін ReplayGain (EBU R128) для FLAC і MP3" --mode kb
uv run python run_cli.py "Плагін організації файлів бібліотеки..." --mode hitl

# Веб-інтерфейс ADK Playground
agents-cli playground
```
