# Плагін організації та перейменування файлів (`library_file_organizer`)

**Етап конвеєра:** `organize` | **Формати:** FLAC, MP3, M4A, OPUS, WAV, ALAC

Організовує та перейменовує аудіофайли бібліотеки у структуру Artist/Year - Album/Track - Title за допомогою Lua-шаблонів із захистом від path traversal та атомарним оновленням SQLite WAL.

## Контракт актора (`kameo`)
- `OrganizeTrack: TrackId -> ResultPath`
- `BatchRename: Vec<TrackId> -> BatchResult`
- `ValidateMetadata: TrackId -> ValidationReport`
- `RollbackMove: (TrackId, OldPath, NewPath) -> Result`

## Конфігурація Lua (`config.lua`)
- `path_template (string, "Artist/Year - Album/Track - Title"): валідований шаблон формування шляху з санітарною обробкою недопустимих файлових символів`
- `target_base_dir (string, "/var/music/organized"): цільова коренева директорія для захисту від виходу за межі шляху`
- `conflict_resolution (string, "rename_suffix"): стратегія вирішення конфліктів імен при збігу шляхів`
- `fallback_artist (string, "Unknown Artist"): значення за замовчуванням для відсутніх або пошкоджених тегів через lofty`

## Відновлення після збою (SQLite WAL)
Ідемпотентне відновлення через атомарні транзакції SQLite WAL з блокуванням рівня бази для уникнення race condition між OrganizeTrack та BatchRename, санітарною обробкою та скануванням metadata на path traversal за межі target_base_dir, а також коректною обробкою пошкоджених файлів через lofty.

## Припущення та відкриті питання
- Таблиця треків у SQLite містить поля id, file_path, artist, year, album, track_number та title разом зі статусом обробки.
- Модуль lofty використовується для читання тегів, а у разі пошкодження файл позначається як помилковий у базі даних.
- SQLite WAL налаштований у режимі суворих транзакцій для запобігання втраті шляхів при паралельному виконанні.

## План тестування (тестованість 4/5)
- OrganizeTrack з валідними тегами та стандартним path_template -> Переміщення файлу у структуровану директорію та оновлення SQLite WAL атомарно
- OrganizeTrack для треку з відсутніми тегами artist та title -> Використання fallback_artist ('Unknown Artist') та збереження файлу за шаблоном
- BatchRename для списку з дубльованими шляхами при conflict_resolution equal 'rename_suffix' -> Успішне перейменування з унікальними суфіксами без втрати даних
- ValidateMetadata з пошкодженим аудіофайлом через lofty -> Повернення звіту про помилку та позначення треку як помилкового в базі даних
- OrganizeTrack зі спробою path traversal (наприклад, тег містить '../../etc/passwd') -> Захист від виходу за межі target_base_dir та повернення помилки валідації
- RollbackMove для існуючої транзакції переміщення -> Успешне повернення файлу на стару позицію та відновлення стану бази даних

### Пропущені граничні випадки
- Пошкоджені аудіофайли FLAC або MP3, які викликають помилку парсингу метаданих у lofty
- Спроба path traversal атаки через шкідливі символи у тегах artist або album під час генерації шляху за Lua-шаблоном
- Відсутність або обмеження прав доступу на запис (read-only) для target_base_dir або цільових файлів на диску
- Ідемпотентні повторні виклики OrganizeTrack для вже перейменованого треку
- Граничні значення конфігурації path_template з порожніми рядками або недопустимими управляючими символами

## Ризики надійності та безпеки даних
- **[HIGH] Data Loss**: Під час виконання BatchRename для Vec<TrackId> переміщення великої кількості файлів із форматами FLAC, MP3, M4A, OPUS, WAV, ALAC у цільову директорію target_base_dir може призвести до часткового збою файлової системи, залишаючи стан SQLite WAL та фізичні файли синхронізованими лише частково, якщо операції move не завершені всередині єдиної транзакції. -> atomic file replace та SQLite transaction boundaries для фіксації кожного переміщення шляху разом із фіксацією у базі даних через RollbackMove.
- **[MEDIUM] Race Condition**: Одночасне виклики акторних повідомлень OrganizeTrack та BatchRename можуть призвести до взаємного блокування або перезапису однакових цільових шляхів Artist/Year - Album/Track - Title, порушуючи стратегію conflict_resolution у режимі rename_suffix. -> SQLite transaction boundaries з ексклюзивним блокуванням рівнів бази даних та bounded concurrency для черги обробки треків.
- **[HIGH] Input Injection**: Пошкоджені або зловмисні теги через lofty, що містять символи traverse штекерів (наприклад, ../), можуть призвести до виходу за межі target_base_dir під час підстановки path_template через Lua. -> path/tag sanitization та жорстка перевірка шляху перед кожною операцією перейменування для гарантування знаходження у target_base_dir.

## Рішення
APPROVE після 2 чернеток (причина зупинки: approved).