import asyncio
import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from telegram import MenuButtonWebApp, Update, WebAppInfo

from core.bot import build_application, set_commands
from core.config import (
    KEEPALIVE_INTERVAL,
    TELEGRAM_WEBAPP_URL,
    TELEGRAM_WEBHOOK_SECRET,
    TELEGRAM_WEBHOOK_URL,
)
from core.scheduler import start_scheduler
from core.webapp import register_webapp

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

application = build_application()


async def keepalive() -> None:
    while True:
        try:
            async with httpx.AsyncClient() as client:
                await client.get(f"{TELEGRAM_WEBHOOK_URL}/", timeout=10)
        except Exception:  # noqa: BLE001
            pass
        await asyncio.sleep(KEEPALIVE_INTERVAL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await application.initialize()
    await application.start()
    await set_commands(application.bot)

    if TELEGRAM_WEBHOOK_URL:
        await application.bot.set_webhook(
            url=f"{TELEGRAM_WEBHOOK_URL}/webhook",
            secret_token=TELEGRAM_WEBHOOK_SECRET,
        )
        if TELEGRAM_WEBAPP_URL:
            await application.bot.set_chat_menu_button(
                menu_button=MenuButtonWebApp(
                    text="Open Choco", web_app=WebAppInfo(url=TELEGRAM_WEBAPP_URL)
                )
            )

    scheduler = start_scheduler(application)

    keepalive_task = asyncio.create_task(keepalive()) if TELEGRAM_WEBHOOK_URL else None

    yield

    if keepalive_task is not None:
        keepalive_task.cancel()
    scheduler.shutdown()
    await application.stop()
    await application.shutdown()


app = FastAPI(lifespan=lifespan)

# The desktop pet (and Mini App) call the API from a webview origin; every
# route below is Bearer-token authenticated per user, so a permissive CORS
# policy only exposes endpoints that already require a session token.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

register_webapp(app)


@app.get("/")
async def health():
    return {"status": "ok"}


@app.post("/webhook")
async def telegram_webhook(request: Request, x_telegram_bot_api_secret_token: str | None = Header(None)):
    if x_telegram_bot_api_secret_token != TELEGRAM_WEBHOOK_SECRET:
        raise HTTPException(status_code=401, detail="Invalid secret token")

    data = await request.json()
    update = Update.de_json(data, application.bot)
    await application.process_update(update)
    return {"ok": True}
