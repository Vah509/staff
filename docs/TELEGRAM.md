# Telegram-бот: настройка (один раз)

PDF → бот → «Відправити» → Cloudflare KV (30 дней) → в программе «Отримати нові документи» → «Входящие» на Диске.

## 1. Бот
1. В Telegram открыть @BotFather, отправить `/newbot`.
2. Задать название и имя (должно заканчиваться на `bot`). Сохранить токен.

## 2. Cloudflare
1. **Storage & Databases → KV → Create namespace**, имя `staff-box`.
2. **Workers & Pages → Create → Start with Hello World**, имя `staff-bot`, **Deploy**.
3. **Edit code**: всё удалить, вставить `cloudflare/worker.js`, **Deploy**.
4. В Worker: **Settings → Bindings → Add → KV namespace**: Variable name `BOX`, namespace `staff-box`.
5. **Settings → Variables and Secrets → Add**: тип **Secret**, имя `LINK_SECRET`, значение: пароль связи (от 32 знаков, латиница и цифры).
6. **Settings → Trigger Events → Add → Cron Triggers**: раз в день (`0 8 * * *`).
7. Скопировать адрес Worker (`https://staff-bot.….workers.dev`).

## 3. Railway
**Variables**: `BOT_WORKER_URL` (адрес Worker), `BOT_SECRET` (тот же пароль связи).

## 4. Программа
1. **Налаштування → Telegram-бот**: вставить токен, **Підключити**.
2. **Прив'язати мій Telegram** → в боте нажать **Start**. Каждый пользователь делает это сам.

## Ограничения
- Только PDF до 10 МБ; за одно нажатие до 20 файлов.
- Токен хранится в Cloudflare KV, не в программе.
- Отозвать доступ пользователя: удалить ключ `user:<id>` в KV.
- Новый файл может появиться с задержкой около минуты.
- Журнал файлов хранится 90 дней.
