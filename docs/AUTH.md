# Вход в приложение

Всё закрыто, кроме `/health`, `/login`, `/auth/*`. Вход через Google (OpenID, только `openid email`), доступ по списку адресов.
Сессия: подписанный cookie на 30 дней, пароли и токены Google не хранятся.

## Переменные окружения (Railway → staff → Variables)
| Переменная | Назначение |
|---|---|
| GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET | OAuth-клиент Google Cloud |
| SESSION_SECRET | длинная случайная строка (подпись cookie) |
| ALLOWED_EMAILS | адреса через запятую |
| PUBLIC_URL | необязательно, https://<домен>, если адрес возврата определяется неверно |
| LOCAL_PASSWORD | необязательно, запасной вход по паролю (ПК без интернета) |
| COOKIE_SECURE | 0 только для локального http, на Railway не задавать |

Адрес возврата в Google Cloud: `<PUBLIC_URL>/auth/callback`.
Если Google или ALLOWED_EMAILS не заданы, войти через Google нельзя.
