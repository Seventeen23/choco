# Choco Roadmap

Where Choco is headed. Tiers 1 and 2 shipped in Aug 2026 (see
[Current.md](Current.md) for what works today); the service layer
(`core/services/`) shared by slash commands and AI tools makes most of what's
left "add a service + register a tool + maybe a cron job".

## Next — polish & known gaps

Found while shipping Tier 1/2; roughly priority order.

- [ ] **Undo intent tool** (`undo_last_action`) — reverses the most recent
  todo/reminder/expense regardless of type, so "actually, undo that" just
  works. (Per-type undo exists: `/expense undo`, `undo_todo` tool.)
- [ ] **Per-user check-in schedule** — morning/noon/evening/digest hours are
  global env vars today; move to `users` columns with sane defaults, settable
  via a future `/settings` surface. Digest day should be per-user too.
- [ ] **Memory curation UX** — memory tools exist but are model-mediated only;
  add `/memories` (list), `/forget <id|all>`, and let plain "forget that I …"
  phrasing hit `forget_fact` more reliably.
- [ ] **Reminder buttons for scheduled pushes** — evening check-in lists
  tomorrow's reminders as text; give them the same Done/Tomorrow buttons the
  fired reminders have.
- [ ] **Mini App expense quick-add** — chips for common categories on the Spent
  tab, backed by `POST /app/api/expenses`.
- [ ] **Mini App reminder calendar** — upcoming reminders as a list/calendar;
  reschedule via tap.
- [ ] **Mini App settings tab** — timezone + check-in hours UI (depends on
  per-user schedule above).

## Tier 3 — infrastructure

- [ ] **Streaming edits** — placeholder message edited as reply chunks arrive.
- [ ] **Tool-use analytics table** — log model tool calls to see real usage
  before adding more surface area.
- [ ] **CI + Docker** — GitHub Actions running pytest/ruff (config already in
  pyproject), Dockerfile for webhook deploys.

## Wellbeing / doomscroll awareness

Deliberately parked until the above settles. Phased plan kept for reference:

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
