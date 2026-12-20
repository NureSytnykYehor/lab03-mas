# Плагін масового транскодування у MP3 320 kbps з атомарною перевіркою (`bulk_transcode_to_mp3`)

**Етап конвеєра:** `export` | **Формати:** FLAC, WAV

Transcodes FLAC and WAV audio files into high-quality MP3 320 kbps using atomic file replacement, thorough decoder integrity checks, strict permission validation before original deletion, and transactional SQLite WAL rollback.

## Контракт актора (`kameo`)
- `TranscodeTrack: TrackPayload -> TranscodeResult`
- `VerifyAndRemoveSource: SourcePathPayload -> DeletionResult`
- `CleanupOrphanedTempFiles: StartupPayload -> CleanupResult`
- `UpdateDatabaseRecord: SqliteStatePayload -> Ack`

## Конфігурація Lua (`config.lua`)
- `bitrate_kbps (integer, 320): цільовий бітрейт для MP3, має бути суворо більше 0`
- `delete_originals (boolean, true): автоматично видаляти оригінальні файли після успішного транскодування та перевірки прав доступу`
- `ffmpeg_threads (integer, 4): кількість потоків для зовнішнього процесу конвертації, має бути суворо більше 0`
- `max_concurrent_jobs (integer, 2): ліміт паралельних завдань транскодування для запобігання вичерпанню ресурсів системи`

## Відновлення після збою (SQLite WAL)
Transcode operations run transactionally with SQLite WAL and automated rollback on write errors; startup phase invokes CleanupOrphanedTempFiles to immediately purge partial or corrupted temporary MP3 outputs, while source file deletion only occurs after successful decoder validation and atomic file replacement.

## Припущення та відкриті питання
- External FFmpeg binary is available in the host system path for actual audio transcoding.
- SQLite WAL database handles concurrent status transitions and atomic rollbacks correctly during bulk operations.
- File system permissions allow reading sources and unlinking files only after strict verification of write and read privileges.

## План тестування (тестованість 5/5)
- Valid FLAC file input, bitrate_kbps = 320, delete_originals = true -> TranscodeTrack succeeds, temporary MP3 created, source verified and removed, database updated
- Corrupted WAV file input -> FFmpeg integrity check fails, no atomic replacement occurs, SQLite transaction rolls back, source remains intact
- delete_originals = true with read-only source file permissions -> VerifyAndRemoveSource rejects deletion, error logged, source file preserved
- Startup phase with leftover temp files from previous crash -> CleanupOrphanedTempFiles purges partial MP3 outputs successfully
- Boundary config value ffmpeg_threads = 0 -> Plugin initialization or execution rejects configuration as invalid due to strict greater-than-zero rule

### Пропущені граничні випадки
- corrupted audio files causing FFmpeg decoder integrity check failure
- missing or read-only tags/permissions on source files preventing deletion
- disk full or I/O API failures during atomic file replacement
- idempotent retries of TranscodeTrack with existing partial temp files
- boundary config values such as bitrate_kbps = 0 or ffmpeg_threads = 0

## Ризики надійності та безпеки даних
- **[HIGH] External API**: Зовнішній бінарний файл FFmpeg може завершитися аварійно або зависнути при пошкодженому вхідному FLAC або WAV файлі, що призведе до блокування потоків транскодування в actor_messages. -> bounded concurrency та таймаути виконання для зовнішнього процесу FFmpeg
- **[HIGH] Data Loss**: Помилка при перевірці прав доступу або під час виклику VerifyAndRemoveSource може призвести до передчасного видалення оригінального файлу FLAC до завершення атомарної заміни MP3. -> atomic file replace та сувора перевірка коду повернення і прав доступу перед видаленням джерела
- **[MEDIUM] Resource Exhaustion**: Масове паралельне транскодування великих аудіофайлів з max_concurrent_jobs та ffmpset_threads може вичерпати системну пам'ять або дисковий простір через одночасну генерацію тимчасових файлів. -> bounded concurrency та запуск CleanupOrphanedTempFiles під час ініціалізації для очищення тимчасових файлів
- **[MEDIUM] Crash Recovery**: Раптове вимкнення живлення або аварія застосунку під час виконання UpdateDatabaseRecord може порушити синхронізацію між станом SQLite WAL та реальним станом файлової системи. -> SQLite transaction boundaries та механізм автоматичного відкату (rollback) при помилках запису

## Підтвердження людини (HITL)
Підтверджено людиною попри ризик Data Loss (HIGH). Підтверджено за умови обов'язкової верифікації вихідного MP3 перед видаленням оригіналу.

## Рішення
APPROVE після 3 чернеток (причина зупинки: approved_by_human).