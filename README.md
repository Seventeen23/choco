# 🐾 Choco

A personal-assistant Telegram bot with an LLM brain. Talk to it like a person —
it manages your todos, reminders, and spending, checks in on you at set hours,
remembers what matters, and can look things up on the web when it doesn't know.
Slash commands still work for everything, but you don't need them.

Built as a single FastAPI service: bot + scheduler + Mini App in one process.

## What it does

| Area | Details |
| --- | --- |
| **Natural chat** | Any message goes to the LLM (OpenRouter by default, free-model rotation with Groq/Gemini/SambaNova fallbacks). The model plans multi-step actions and calls tools itself. |
| **Todos** | Add, complete, rename, delete — via chat or AI tools. |
| **Reminders** | One-time ("aug 16 9am"), daily, weekly, monthly, every-N-days. Fired reminders come with **Done / Snooze 10 min / Tomorrow** buttons. |
| **Expenses** | Log purchases in chat, get today/week/month summaries by category. |
| **Check-ins** | Good-morning (weather + day summary) at `MORNING_HOUR`, a noon nudge, and an evening wrap-up (open tasks + tomorrow's reminders). Per-user stamps prevent double sends. |
| **Weekly digest** | Sunday evening: spending by category, tasks completed, upcoming week. |
| **Long-term memory** | The model saves facts about you (`remember_fact`) and recalls them in later chats — preferences persist. |
| **Web answers** | `web_search` and `fetch_url` tools (keyless Jina proxy) so chat isn't limited to your personal data. |
| **Voice notes** | Send a voice message; it's transcribed via Groq Whisper and answered like text. |
| **Mini App** | "Open Choco" menu button launches a themed in-Telegram UI: todos, reminders, and spending dashboards. |

## Stack

Python 3.11+ · python-telegram-bot · FastAPI · APScheduler · OpenRouter/Groq/Gemini · Supabase (Postgres) · vanilla JS for the Mini App.

```
core/
  ai/          providers (rotation), prompts, chat loop, tools, web tools, speech
  services/    todos, reminders, expenses, memories, reports, day summary
  handlers/    slash-command handlers
  auth.py      whitelist gating        scheduler.py   cron jobs (morning/noon/evening/digest)
  callbacks.py reminder button actions  webapp.py     Mini App API + static serving
  db.py        Supabase access          timeutil.py   per-user timezone handling
webapp/        Mini App UI (single HTML file)
main.py        webhook mode             poll.py       local polling mode
schema.sql     Supabase tables          ROADMAP.md    where this is headed
```

## Setup

1. **Supabase** — create a project and run `schema.sql` in the SQL editor.
2. **BotFather** — create a bot, grab the token.
3. **Keys** — free OpenRouter key is enough ([openrouter.ai/keys](https://openrouter.ai/keys)); optional Groq key enables voice + fallbacks.

```bash
cp .env.example .env      # fill in TELEGRAM_BOT_TOKEN, OPENROUTER_API_KEY, SUPABASE_URL, SUPABASE_KEY
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
```

### Run locally (no public URL needed)

```bash
python poll.py
```

### Deploy (webhook mode)

Point `TELEGRAM_WEBHOOK_URL` at a public HTTPS URL and run:

```bash
uvicorn main:app --host 0.0.0.0 --port $PORT
```

Works on Render/Railway/Fly free tiers. Set `TELEGRAM_WEBAPP_URL` too and the
Mini App menu button appears automatically.

Access is gated by `ALLOWED_IDS` / `ALLOWED_USERNAMES`; leave both empty to
allow anyone.

### Environment reference

See [.env.example](.env.example) — every variable is documented there,
including check-in hours (`MORNING_HOUR`, `NOON_HOUR`, `EVENING_HOUR`),
digest schedule (`DIGEST_DAY`, `DIGEST_HOUR`), and AI tuning knobs.

## Development

```bash
pytest            # 90+ tests, DB fully stubbed — no Supabase needed
ruff check .
```

Tests stub the DB layer, so the suite runs anywhere Python runs. CI config
doesn't exist yet — see the roadmap's Tier 3.

## Notes & limits

- Timezones are per-user (`/tz Asia/Manila Davao`); all scheduling converts to
  the user's local time.
- Web tools go through Jina's reader (rate-limited per IP, no key needed).
- Voice needs `GROQ_API_KEY`; without it the bot says so instead of failing.
- Wellbeing/doomscroll features are designed but deliberately not built yet —
  see [ROADMAP.md](ROADMAP.md) for the phased plan and the native-companion
  ladder.
