# Choco Pet — desktop virtual pet

An always-on-top, transparent, borderless Tauri window with a chibi cat that
reflects your live Choco state — todos, reminders, and spending — plus its own
little personality (blinking, wandering, purring when you pet it).

## Quick start (dev)

1. Run the backend with the pet endpoint enabled:

   ```bash
   cd ..   # choco/
   # in .env set:
   #   PET_API_SECRET=some-long-random-secret
   uvicorn main:app --host 0.0.0.0 --port 8000
   ```

2. Point the pet at it. Config lives in `~/.config/choco-pet/config.json` and
   is read on launch (no rebuild needed):

   ```json
   {
     "apiUrl": "http://localhost:8000",
     "apiSecret": "some-long-random-secret",
     "telegramId": 123456789,
     "pollMs": 30000,
     "chatUrl": "https://t.me/YourBotUsername"
   }
   ```

   Replace `telegramId` with your own Telegram user id (the same one
   `ALLOWED_IDS` uses). You can also drop a `config.json` next to `ui/` for a
   plain-browser preview.

3. Run the desktop app:

   ```bash
   cd src-tauri
   cargo run
   ```

   Or, for a browser preview without Rust, serve this `ui/` folder
   (`python3 -m http.server 5173` from `ui/`) — the pet cycles through moods
   instead of talking to the API.

## Controls

- **Drag** the top bar to move Choco (position is remembered across restarts).
- **Click** the cat to pet it (hearts + happy bounce). **Right-click** to poke it.
- **Tray icon**: show/hide, open Choco chat, quit.
- **Hover** the top bar for a live summary: `3 todos left · next reminder at 2pm · $12 today`.

## How state sync works

The pet exchanges its shared secret for a short-lived session token at
`POST /app/api/pet-token`, then polls `GET /app/api/pet-state` (default every
30s). The backend derives a mood from your data (`happy` when caught up, `busy`
with 5+ open todos, `alert` with an upcoming reminder, `sleepy` 1–5am) plus a
one-line summary for the bar. No new database tables were needed — it reads the
existing todos / reminders / expenses tables.

## Building a release bundle

```bash
cd src-tauri
cargo tauri build   # needs `cargo install tauri-cli` or use `npx tauri build`
```

## Roadmap status

- [x] Transparent, always-on-top, borderless draggable window + tray
- [x] Idle animations (blink, breathe, tail wag, wander), click reactions
- [x] Pet-state sync + mood derivation + hover summary
- [x] Ambient speech bubbles + procedural cat (no assets required)
- [ ] Swap procedural cat for the 16x16 sprite atlas animations
- [ ] Global hotkey to summon/dismiss
- [ ] Drag-and-drop text onto the pet to send to Choco
- [ ] Pet reacts to fired reminders (waves a sign)