// Telegram-бот Staff. Потрібно: KV binding BOX, secret LINK_SECRET, Cron Trigger раз на добу.
const DAY = 86400, KEEP = 30, BATCH = 20, MAX = 10 * 1024 * 1024;
const now = () => new Date().toISOString();
const when = iso => new Date(iso).toLocaleString("uk-UA", {timeZone: "Europe/Kyiv", dateStyle: "short", timeStyle: "short"});
const json = (data, status = 200) => new Response(JSON.stringify(data), {status, headers: {"content-type": "application/json"}});

async function tg(env, method, body) {
  const token = await env.BOX.get("token");
  const r = await fetch(`https://api.telegram.org/bot${token}/${method}`,
    {method: "POST", headers: {"content-type": "application/json"}, body: JSON.stringify(body)});
  return r.json();
}
const say = (env, chat, text, button) => tg(env, "sendMessage", {chat_id: chat, text,
  ...(button && {reply_markup: {inline_keyboard: [[{text: "Відправити", callback_data: "send"}]]}})});

async function list(env, prefix) {
  let cursor, keys = [];
  do {
    const page = await env.BOX.list({prefix, cursor});
    keys.push(...page.keys);
    cursor = page.list_complete ? null : page.cursor;
  } while (cursor);
  return keys;
}

async function send(env, chat) {
  const pending = await list(env, `pend:${chat}_`);
  if (!pending.length) return say(env, chat, "Немає файлів для відправки.");
  const token = await env.BOX.get("token");
  const done = [], failed = [];
  for (const k of pending.slice(0, BATCH)) {
    const f = k.metadata, id = k.name.slice(5);
    try {
      const info = await tg(env, "getFile", {file_id: f.file_id});
      const r = await fetch(`https://api.telegram.org/file/bot${token}/${info.result.file_path}`);
      if (!r.ok) throw new Error(r.status);
      const meta = {name: f.name, by: f.by, chat, received: now()};
      await env.BOX.put(`file:${id}`, await r.arrayBuffer(), {metadata: meta, expirationTtl: KEEP * DAY});
      await env.BOX.put(`log:${id}`, "", {metadata: meta, expirationTtl: 90 * DAY});
      await env.BOX.delete(k.name);
      done.push(f.name);
    } catch (e) { failed.push(f.name); }
  }
  let text = done.length ? `Записано в тимчасове сховище: ${done.length} (${when(now())})\n` + done.join("\n") : "";
  if (failed.length) text += `\n\nНе вдалося записати:\n` + failed.join("\n");
  return say(env, chat, text.trim(), failed.length > 0 || pending.length > BATCH);
}

async function update(env, u) {
  if (u.callback_query) {
    const q = u.callback_query;
    if (!(await env.BOX.get(`user:${q.from.id}`))) return;
    await tg(env, "answerCallbackQuery", {callback_query_id: q.id, text: "Відправляю…"});
    return send(env, q.message.chat.id);
  }
  const m = u.message;
  if (!m || m.chat.type !== "private") return;
  const start = (m.text || "").match(/^\/start (\S+)/);
  if (start) {
    const email = await env.BOX.get(`code:${start[1]}`);
    if (!email) return say(env, m.chat.id, "Посилання застаріло. Натисніть «Прив’язати» в програмі ще раз.");
    await env.BOX.put(`user:${m.from.id}`, email);
    await env.BOX.delete(`code:${start[1]}`);
    return say(env, m.chat.id, "Telegram прив’язано. Надсилайте PDF.");
  }
  const by = await env.BOX.get(`user:${m.from.id}`);
  if (!by) return say(env, m.chat.id, "Немає доступу. Прив’яжіть Telegram у програмі.");
  const d = m.document;
  if (!d) return say(env, m.chat.id, "Приймаю тільки PDF, надісланий як файл.");
  const name = (d.file_name || "файл.pdf").slice(-100);
  if (!name.toLowerCase().endsWith(".pdf")) return say(env, m.chat.id, `${name}: це не PDF.`);
  if (d.file_size > MAX) return say(env, m.chat.id, `${name}: більше 10 МБ.`);
  await env.BOX.put(`pend:${m.chat.id}_${m.message_id}`, "",
    {metadata: {name, by, file_id: d.file_id}, expirationTtl: DAY});
  return say(env, m.chat.id, `Отримано: ${name}. Натисніть «Відправити», щоб записати всі файли.`, true);
}

async function api(env, request, url) {
  const path = url.pathname, body = request.method === "POST" ? await request.json() : null;
  if (path === "/api/config") { await env.BOX.put("token", body.token); return json({ok: true}); }
  if (path === "/api/code") { await env.BOX.put(`code:${body.code}`, body.email, {expirationTtl: 3600}); return json({ok: true}); }
  if (path === "/api/state") return json({
    files: (await list(env, "file:")).map(k => ({id: k.name.slice(5), name: k.metadata.name})),
    log: (await list(env, "log:")).map(k => k.metadata)});
  if (path === "/api/file") {
    const data = await env.BOX.get(`file:${url.searchParams.get("id")}`, "arrayBuffer");
    return data ? new Response(data) : json({error: "немає файлу"}, 404);
  }
  if (path === "/api/done") {
    const chats = {};
    for (const k of await list(env, "file:")) {
      const id = k.name.slice(5);
      if (!body.ids.includes(id)) continue;
      const meta = k.metadata;
      await env.BOX.put(`log:${id}`, "", {metadata: {...meta, downloaded: now()}, expirationTtl: 90 * DAY});
      await env.BOX.delete(k.name);
      (chats[meta.chat] ||= []).push(meta.name);
    }
    for (const [chat, names] of Object.entries(chats))
      await say(env, chat, `Файли завантажено в програму: ${names.length} (${when(now())})\n` + names.join("\n"));
    return json({ok: true});
  }
  return json({error: "невідомий запит"}, 404);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url), secret = env.LINK_SECRET;
    if (!secret) return json({error: "LINK_SECRET не задано"}, 500);
    if (url.pathname === "/tg") {
      if (request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== secret) return json({error: "ні"}, 403);
      await update(env, await request.json());
      return json({ok: true});
    }
    if (request.headers.get("Authorization") !== `Bearer ${secret}`) return json({error: "ні"}, 403);
    return api(env, request, url);
  },
  // раз на добу: за 5 днів до видалення незабраних файлів
  async scheduled(_, env) {
    for (const k of await list(env, "file:")) {
      const age = Math.floor((Date.now() - Date.parse(k.metadata.received)) / (DAY * 1000));
      if (age === KEEP - 5)
        await say(env, k.metadata.chat, `Файл ${k.metadata.name} не забрано. Через 5 днів його буде видалено.`);
    }
  },
};
