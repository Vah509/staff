# Инфраструктура (без секретов)

Telegram-бот (Cloudflare): переменные `BOT_WORKER_URL`, `BOT_SECRET`; шаги в `TELEGRAM.md`.

## GitHub
- Репозиторий `Vah509/staff`, ветка `main`; сейчас публичный (на время разработки), перед реальными данными сделать приватным.
- Секреты Actions: `TELEGRAM_TOKEN`, `TELEGRAM_TO`.
- Workflow `unzip-and-update.yml` (по загрузке архива в `ai-updates/`) и `repo-cleanup.yml` (ручной запуск, удаление файлов по списку из `cleanup-requests/`). Меняются только вручную на GitHub.

## Railway
- Проект Staff, окружение production. Сервисы: `staff` (деплой из GitHub, Dockerfile, домен `staff-production-bc9e6ecc.up.railway.app`) и `Postgres` (с томом).
- Переменные сервиса `staff`:

| Переменная | Назначение |
|---|---|
| DATABASE_URL | ссылка на Postgres (`${{Postgres.DATABASE_URL}}`) |
| GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET | OAuth-клиент Google |
| SESSION_SECRET | подпись cookie сессии (и ключ шифрования токена, если нет TOKEN_KEY) |
| ALLOWED_EMAILS | разрешённые адреса через запятую |
| PUBLIC_URL | адрес приложения (для redirect URI) |
| DRIVE_ROOT_FOLDER_ID | ID рабочей папки на Диске |
| DRIVE_ACCOUNT | проектный аккаунт Диска |
| TOKEN_KEY | необязательно, отдельный ключ шифрования |
| LOCAL_PASSWORD | необязательно, только для ПК без интернета |
| COOKIE_SECURE | `0` только для локального http |

## Google Cloud (проект Staff)
- Google Auth Platform: экран согласия External, In production, без логотипа; домашняя страница `/`, политика `/privacy`; авторизованный домен: домен Railway.
- Клиент OAuth «Staff» (Web application). Redirect URI: `<PUBLIC_URL>/auth/callback` и `<PUBLIC_URL>/drive/callback`.
- Google Drive API включён.

## Google Диск
- Отдельный проектный аккаунт; корневая папка `Staff`, подпапки: Входящие, Обработано, Ошибки, Отчёты (создаются со страницы `/drive`).

## Локально
`pip install -r requirements.txt`, `uvicorn app.main:app`. Тесты: `pytest`. По умолчанию SQLite `local.db`.
