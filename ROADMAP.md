# Choco Roadmap

Where Choco is headed. The refactor (Aug 2026) gave us a service layer
(`core/services/`) shared by slash commands and AI tools — every item below is
"add a service + register a tool + maybe a cron job", in rough order.

## Tier 1 — high value, low effort

- [ ] **Undo intent tool** (`undo_last_action`) — reverses the most recent
  todo/reminder/expense regardless of type, so "actually, undo that" just works.
- [ ] **Proactive evening check-in** — cron job at a user-configured evening hour:
  open tasks + tomorrow's reminders, inline buttons to reschedule/complete.
  Mirrors `morning.py`; reuses the scheduler.
- [ ] **Long-term memory** — `memories` table (`user_id`, `content`, `created_at`),
  tools `remember_fact` / `recall_facts`; inject top facts into SYSTEM_PROMPT so
  preferences ("I'm vegetarian") persist across chats.
- [ ] **Weekly digest** — Sunday cron: spending by category (via
  `services/expenses.aggregate`), tasks completed, reminders kept.

## Tier 2 — genuinely agentic

- [ ] **Multi-step planning** — prompt nudge to plan-then-execute; raise
  `MAX_TOOL_ROUNDS` for complex turns ("plan my trip" → todos + reminders +
  budget in one turn).
- [ ] **Web answers tool** — `web_search` / `fetch_url` tools so chat isn't
  limited to personal data (free-tier friendly providers).
- [ ] **Interactive reminders** — on fire, send [Done] [Snooze 10m] [Tomorrow]
  inline keyboard; callback handlers call `services/reminders.py`.
- [ ] **Voice notes** — transcribe incoming voice via Groq Whisper, feed text to
  `chat_reply`.

## Tier 3 — infrastructure

- [ ] **Streaming edits** — placeholder message edited as reply chunks arrive.
- [ ] **Tool-use analytics table** — log model tool calls to see real usage
  before adding more surface area.
- [ ] **CI + Docker** — GitHub Actions running pytest/ruff (config already in
  pyproject), Dockerfile for webhook deploys.

## Wellbeing / doomscroll awareness

- [ ] Phase A — passive detection: `services/habits.py` heuristics over
  chat_history (late-night clusters, marathon sessions); gentle cat nudge,
  1/day cap, silent if ignored twice; `/nudges off|on`; `nudge_state` table
  + `users.nudges_enabled`.
- [ ] Phase B — self-report: `screen_logs` table, `log_screen_time` /
  `get_screen_trend` AI tools, wired into evening check-in + weekly digest.
- [ ] Phase C — device-data readiness: `POST /ingest/screen-time` endpoint
  (secret-guarded, keyed by telegram_id) + documented Tasker/MacroDroid
  recipe for Android. Native companion deferred until validated; iOS
  Screen Time needs the Family Controls entitlement (hard).

## Mobile direction

Decision: **Telegram-first with Mini Apps**, not a native app.

Sequencing ladder:

0. Tier-1 agentic features first — memory, evening check-in, weekly digest.
   Retention before client work.
1. Keep the bot as the agent/backend — it already owns auth (telegram_id),
   scheduling, and data access.
2. Build a Telegram Mini App (web UI inside Telegram) for things chat is bad
   at: expense dashboards, calendar views, settings. Build it as a standard
   PWA served by FastAPI at `/app` so it can later be wrapped with
   Capacitor/TWA if native ever happens.
3. Gmail / Google Calendar integrations live in the backend either way — OAuth
   happens once through an inline-button web flow, then the bot acts on the
   user's behalf. No app store required.
4. Native companion app only for what genuinely needs OS access (screen-time
   ingest → `/ingest/screen-time`), Android-first via UsageStatsManager;
   Tasker recipe as the zero-code stopgap.
5. Revisit full native only with validated demand from non-Telegram users.

Landmines to remember:

- Gmail restricted scopes trigger Google's CASA security assessment once
  public (~$500+/yr + re-reviews); stay in testing mode (100 users) until
  then. Calendar scopes are lighter.
- iOS screen-time features require the Family Controls entitlement and are
  likely to be rejected for a solo project — treat as last-resort.
