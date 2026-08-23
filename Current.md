# Choco — Current Functionality

Snapshot of everything that works today (Aug 2026). For what's next, see
[ROADMAP.md](ROADMAP.md); for setup and running, see [README.md](README.md).

## AI chat core

- **Natural conversation** — any non-command message goes through an LLM chat
  loop with tool use. Choco has a warm, playful cat persona but is instructed
  to never sacrifice usefulness for cuteness.
- **Multi-provider rotation** — OpenRouter primary (`openrouter/free`
  auto-discovers and ranks free models, cached ~6h), with Groq, Gemini, and
  SambaNova as fallbacks when a key exists. Rate-limited/exhausted providers
  are benched until midnight UTC and skipped automatically.
- **Plan-then-execute tool loop** — up to 8 tool rounds per reply; each round
  copies the transcript so a failed provider can't leak partial tool calls
  into the retry.
- **Non-blocking execution** — every LLM call, DB-backed tool handler, and web
  request runs off the event loop (`asyncio.to_thread`).
- **Conversation memory** — last 20 messages per user are sent as context;
  replies and user messages are persisted.

## What Choco can do on your behalf

**Todos** — add one, add several at once, list open, complete, rename, delete,
clear all. Via slash commands *and* automatically when you ask in chat.

**Reminders** — flexible parsing: `"aug 16 9am"`, `"8/16"`, `"tomorrow 14:00"`,
`"every friday 18:00"`, `"every month"`, `"every N days"`. List upcoming,
cancel by id. All converted to/from the user's local timezone.

- Fired reminders arrive with **✅ Done / 💤 Snooze 10 min / 📅 Tomorrow**
  inline buttons; actions are ownership-checked, recurring ones reschedule
  past downtime instead of spamming missed occurrences.

**Expenses** — log amounts with category + note, summaries for
today/week/month, undo the latest entry, edit recent entries (AI tool).

**Long-term memory** — the model saves facts about you (`remember_fact`),
recalls them (`recall_facts`), and deletes them (`forget_fact`). A curated
memory block is injected into every system prompt, so things like dietary
preferences persist across chats.

**Web answers** — `web_search` (DuckDuckGo results via Jina reader) and
`fetch_url` (any public page → readable text). SSRF-guarded: private/local
addresses are refused. Keyless, rate-limited per IP.

**Voice notes** — send a voice message and it's transcribed (Groq Whisper),
echoed back, and answered like typed text. Degrades gracefully without a
Groq key.

## Proactive pushes (all per-user local time)

| Push | When | Content |
| --- | --- | --- |
| Good morning | `MORNING_HOUR` (default 7) | Random greeting + cat GIF + weather for your city + today's plan summary |
| Noon check-in | `NOON_HOUR` (default 12) | Progress nudge: open tasks so far |
| Evening wrap-up | `EVENING_HOUR` (default 21) | Open tasks + tomorrow's reminders |
| Weekly digest | Sunday `DIGEST_HOUR` (default 20) | Spending by category, tasks completed, reminders kept |

Each sweep runs every minute, matches users whose local clock hits the target
hour, and stamps completion per user per day — restarts and missed minutes
never double-send.

## Mini App ("Open Choco" menu button)

Served at `/app` from the same FastAPI process:

- **Todos tab** — add, complete (with haptic tick), delete.
- **Reminders tab** — upcoming list with local times, cancel.
- **Spent tab** — today/week/month totals + category bars.
- Themed by Telegram `themeParams`, haptic feedback, safe-area aware.
- **Auth**: Telegram `initData` HMAC-verified per spec, exchanged for a signed
  7-day session token; every API route is scoped to that telegram_id. No
  passwords anywhere.
- Menu button auto-registers when `TELEGRAM_WEBAPP_URL` is set.

## Slash commands (kept as fallback)

`/start`, `/help`, `/tz <tz> [city]`, `/todo …`, `/remind …`,
`/reminders`, `/unremind`, `/expense …`

## Platform & ops

- **Per-user timezones** — IANA names or UTC offsets (`UTC+8`); every
  schedule, reminder, digest, and report converts to the user's local time.
  Optional weather city per user.
- **Access control** — optional `ALLOWED_IDS` / `ALLOWED_USERNAMES` whitelist
  enforced on every message, callback, and voice note.
- **Two run modes** — webhook (`main.py`, FastAPI, secret-header verified,
  self-ping keepalive for free tiers) and polling (`poll.py`) for local dev.
- **Scheduler** — APScheduler inside the same process: reminder dispatch,
  morning routine, noon/evening sweeps, weekly digest.
- **Storage** — Supabase/Postgres via `schema.sql` (users, todos with
  `completed_at`, reminders, expenses, chat_history, memories, daily stamp
  columns).

## Quality

- **95 tests**, fully stubbed DB — no Supabase needed to run the suite.
  Covers services, slash handlers, AI tools (incl. async executor), chat loop
  happy path + provider fallback, reminder callbacks, check-in reports,
  Mini App auth.
- **ruff** clean (E/F/W/I/UP/B rules, line length 120).

## Deliberately not built yet

Wellbeing/doomscroll detection, streaming replies, CI+Docker, undo-intent
tool, per-user check-in schedules — tracked in [ROADMAP.md](ROADMAP.md).
