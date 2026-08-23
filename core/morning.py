import logging
import random
from datetime import datetime
from urllib.parse import quote

import httpx
from telegram.ext import Application

from core import db
from core.config import DEFAULT_CITY, MORNING_HOUR
from core.services.day_summary import build_day_summary
from core.timeutil import user_tz

logger = logging.getLogger(__name__)

GREETINGS = [
    "Good morning! ☀️",
    "Rise and shine! 🌅",
    "Good morning! Let's make it a good one. 🚀",
    "Morning! Coffee time ☕",
    "Good morning, sunshine! 🌞",
    "Top of the morning to you! 🍀",
    "Wakey wakey! Time to conquer the day. 💪",
    "Good morning! Hope you slept well. 😴➡️😊",
    "Hello, early bird! 🐦",
    "New day, new possibilities. Good morning! ✨",
    "Morning! Let's get this bread. 🍞",
    "Good morning, champ! Let's crush today's goals. 🏆",
    "Sun's up, let's go! 🌤️",
    "Good morning! Sending you good vibes. 🌈",
    "Hey there, good morning! Hope it's a great one. 🌸",
]

GIF_URLS = [
    "https://cataas.com/cat/gif",
    "https://cataas.com/cat/cute/gif",
    "https://cataas.com/cat/kitten/gif",
    "https://cataas.com/cat/gif?tag=cute",
    "https://cataas.com/cat/gif?tag=love",
    "https://cataas.com/cat/gif?tag=funny",
    "https://cataas.com/cat/gif?tag=morning",
    "https://cataas.com/cat/gif?tag=happy",
    "https://cataas.com/cat/says/Good%20Morning?gif=true",
]

async def fetch_weather(city: str = "") -> str | None:
    try:
        url = f"https://wttr.in/{quote(city)}/?format=j1" if city else "https://wttr.in/?format=j1"
        async with httpx.AsyncClient(timeout=10) as client:
            res = await client.get(url)
            res.raise_for_status()
            data = res.json()
        cur = data["current_condition"][0]
        temp = cur["temp_C"]
        desc = cur["weatherDesc"][0]["value"].strip()
        humidity = cur["humidity"]
        area = data["nearest_area"][0]
        loc = area["areaName"][0]["value"]
        region = area.get("region", [{}])[0].get("value")
        if region and region.lower() != loc.lower():
            loc = f"{loc}, {region}"
        return f"{loc}: {desc}, {temp}°C, humidity {humidity}%"
    except Exception:
        return None


async def morning_routine(application: Application):
    for user in db.all_users():
        try:
            tz = user_tz(user)
            now = datetime.now(tz)

            # last_morning guards duplicates, so any minute of the hour works —
            # a restart mid-hour no longer skips the user for that day.
            if now.hour != MORNING_HOUR:
                continue
            if user.get("last_morning") == now.date().isoformat():
                continue

            weather = await fetch_weather(user.get("city") or DEFAULT_CITY)
            greeting = random.choice(GREETINGS)
            summary = build_day_summary(user, weather)
            chat_id = user["telegram_id"]

            try:
                await application.bot.send_animation(
                    chat_id=chat_id,
                    animation=random.choice(GIF_URLS),
                    caption=greeting,
                )
            except Exception:
                await application.bot.send_message(chat_id=chat_id, text=greeting + "\n" + "\n".join(summary))
            else:
                await application.bot.send_message(chat_id=chat_id, text="\n".join(summary))

            db.set_last_morning(user["id"], now.date().isoformat())
        except Exception as exc:
            logger.exception("Morning routine failed for user %s: %s", user.get("id"), exc)
