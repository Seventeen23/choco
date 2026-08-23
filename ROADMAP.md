# Choco Roadmap

Where Choco is headed. The refactor (Aug 2026) gave us a service layer
(`core/services/`) shared by slash commands and AI tools — every item below is
"add a service + register a tool + maybe a cron job", in rough order.

## Tier 1 — high value, low effort

- [ ] **Undo intent tool** (`undo_last_action`) — reverses the most recent
  todo/reminder/expense regardless of type, so "actually, undo that" just works.
- [x] **Proactive evening check-in** — cron job at a user-configured evening hour:
  open tasks + tomorrow's reminders, inline buttons to reschedule/complete.
  Mirrors `morning.py`; reuses the scheduler. *(Shipped Aug 2026: noon + evening
  sweeps in `core/checkins.py`, per-user stamp columns prevent double sends.)*
- [x] **Long-term memory** — `memories` table (`user_id`, `content`, `created_at`),
  tools `remember_fact` / `recall_facts`; inject top facts into SYSTEM_PROMPT so
  preferences ("I'm vegetarian") persist across chats. *(Shipped, incl.
  `forget_fact`.)*
- [x] **Weekly digest** — Sunday cron: spending by category (via
  `services/expenses.aggregate`), tasks completed (via `todos.completed_at`),
  reminders kept. *(Shipped.)*

## Tier 2 — genuinely agentic

- [x] **Multi-step planning** — prompt nudge to plan-then-execute; raise
  `MAX_TOOL_ROUNDS` for complex turns ("plan my trip" → todos + reminders +
  budget in one turn). *(Done; default now 8.)*
- [x] **Web answers tool** — `web_search` / `fetch_url` tools so chat isn't
  limited to personal data. *(Shipped via the keyless Jina reader proxy with an
  SSRF guard; tool execution runs off the event loop.)*
- [x] **Interactive reminders** — on fire, send [Done] [Snooze 10m] [Tomorrow]
  inline keyboard; callback handlers call `services/reminders.py`.
  *(Shipped in `core/callbacks.py`, ownership-checked.)*
- [x] **Voice notes** — transcribe incoming voice via Groq Whisper, feed text to
  `chat_reply`. *(Shipped.)*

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

## Mini App — shipped Aug 2026

The Telegram-first bet is live:

- `/app` on the FastAPI server serves a single-page UI (vanilla JS,
  `webapp/index.html`) themed by Telegram's `themeParams`, with haptic
  feedback. Tabs: **Todos** (add / complete / delete), **Reminders**
  (list / cancel), **Spent** (today / week / month totals + category bars).
- Auth: Telegram `initData` HMAC-verified per spec, exchanged for a signed
  7-day session token (`core/webapp_auth.py`); every API route is scoped to
  that telegram_id. No passwords, no third-party auth.
- The "Open Choco" chat menu button appears when `TELEGRAM_WEBAPP_URL` is set.
- Because it's plain web, the same page can later be wrapped with Capacitor or
  a TWA for app stores without a rewrite.

Mini App backlog (next candidates):

- [ ] Expense logging from the Spent tab (quick-add chips for common categories).
- [ ] Calendar view of upcoming reminders; reschedule via drag/tap.
- [ ] Settings tab (timezone, check-in hours, nudge toggles) instead of /tz flags.

## Native companion capabilities

Only what genuinely needs OS access; everything else stays in the bot/backend.

- [ ] **Screen-time ingest** — Android first: Tasker/MacroDroid recipe POSTing
  daily usage to `POST /ingest/screen-time` (secret-guarded, keyed by
  telegram_id); native UsageStatsManager wrapper only if the recipe proves
  demand. Feeds `screen_logs` → evening check-in + weekly digest.
- [ ] **Home-screen widget** — read-only "today": open todos count, next
  reminder, spend total. Android Glance / iOS WidgetKit hitting the same API;
  needs an installed app, so it rides along with any future Capacitor wrap.
- [ ] **Share-sheet capture** — share links/screenshots straight to Choco
  ("save this", "remind me about this") instead of copy-pasting into chat.
- [ ] **Push notifications** are already solved by Telegram itself — do not
  rebuild.

Landmines to remember:

- Gmail restricted scopes trigger Google's CASA security assessment once
  public (~$500+/yr + re-reviews); stay in testing mode (100 users) until
  then. Calendar scopes are lighter.
- iOS screen-time features require the Family Controls entitlement and are
  likely to be rejected for a solo project — treat as last-resort.
