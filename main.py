from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Header, HTTPException
from telegram import Update

from core.config import TELEGRAM_WEBHOOK_URL, TELEGRAM_WEBHOOK_SECRET
from core.bot import build_application, set_commands
from core.scheduler import start_scheduler

application = build_application()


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

    scheduler = start_scheduler(application)

    yield

    scheduler.shutdown()
    await application.stop()
    await application.shutdown()


app = FastAPI(lifespan=lifespan)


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
