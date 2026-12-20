"""Готові відповіді агентів music-manager для офлайн-тестів."""

REQUEST = (
    "Плагін ReplayGain (EBU R128) для аналізу гучності аудіофайлів FLAC і MP3 "
    "та запису відповідних тегів без перекодування."
)

GOOD_SPEC = {
    "plugin_name": "replaygain_analyzer",
    "title": "Аналізатор гучності ReplayGain (EBU R128)",
    "pipeline_stage": "normalize",
    "summary": (
        "Обчислює інтегровану гучність і true-peak за стандартом EBU R128 "
        "та записує теги ReplayGain через lofty без перекодування аудіопотоку."
    ),
    "supported_formats": ["FLAC", "MP3", "OPUS"],
    "actor_messages": [
        "AnalyzeTrack: TrackRef -> LoudnessStats",
        "WriteGainTags: WriteGainCmd -> TagWriteResult",
    ],
    "lua_config_keys": [
        "target_lufs (number, -18.0): цільова гучність EBU R128 у LUFS",
        "overwrite_existing (boolean, false): чи перезаписувати наявні теги ReplayGain",
    ],
    "recovery_policy": (
        "Запис тегів виконується у тимчасовий файл з атомарним rename; "
        "статус треку в SQLite WAL оновлюється лише після fsync, тож повторний "
        "запуск після збою ідемпотентно переобробляє незавершені треки."
    ),
    "assumptions": [
        "Декодування PCM виконується через symphonia або ffmpeg без зміни вихідного файлу."
    ],
}

QA_OK = {
    "testability": 5,
    "missing_cases": ["Трек із нульовою тривалістю або тишею (-inf LUFS)"],
    "test_cases": [
        "Валідний FLAC без тегів ReplayGain -> записано REPLAYGAIN_TRACK_GAIN і PEAK",
        "Трек із наявними тегами та overwrite_existing=false -> файл не змінено",
        "Пошкоджений заголовок MP3 -> повернено помилку без псування файлу та БД",
    ],
}

REL_OK = {
    "risks": [
        {
            "category": "Crash Recovery",
            "severity": "medium",
            "description": "Збій живлення під час запису тегів залишає розсинхронізацію зі SQLite",
            "mitigation": "Атомарний запис через тимчасовий файл і оновлення статусу в SQLite WAL після rename",
        },
        {
            "category": "Resource Exhaustion",
            "severity": "low",
            "description": "Одночасне декодування великих 24-бітних FLAC перевантажує CPU",
            "mitigation": "Обмеження пулу воркерів актора через параметр конфігурації max_workers",
        },
    ]
}

REL_HIGH_DATALOSS = {
    "risks": [
        {
            "category": "Data Loss",
            "severity": "high",
            "description": "Некоректний перезапис тегів на місці може пошкодити унікальний FLAC-файл",
            "mitigation": "Копіювання у тимчасовий файл, верифікація контрольної суми та атомарний rename",
        },
        {
            "category": "Crash Recovery",
            "severity": "medium",
            "description": "Обрив після оновлення файлу до коміту в SQLite",
            "mitigation": "Ідемпотентний повторний прохід для треків у статусі Processing",
        },
    ]
}

APPROVE = {"decision": "APPROVE", "comments": []}
REVISE = {
    "decision": "REVISE",
    "comments": [
        "Додай обробку пошкоджених файлів і ключ max_workers у lua_config_keys."
    ],
}
