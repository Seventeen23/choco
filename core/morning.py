import random
from datetime import datetime
from urllib.parse import quote

import httpx
from telegram.ext import Application

from core import db
from core.config import DEFAULT_CITY, MORNING_HOUR
from core.timezone import parse_utc, user_tz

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

def fetch_weather(city: str = "") -> str | None:
    try:
        url = f"https://wttr.in/{quote(city)}/?format=j1" if city else "https://wttr.in/?format=j1"
        res = httpx.get(url, timeout=10)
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


def _day_summary(user: dict, weather: str | None) -> list[str]:
    lines = []

    if weather:
        lines.append(f"🌤️ {weather}")

    todos = db.todo_count(user["id"])
    if todos:
        lines.append(f"📋 You have {todos} open task(s).")
    else:
        lines.append("📋 No open tasks. 🎉")

    tz = user_tz(user)
    today = datetime.now(tz).date()
    due_today = []
    for r in db.list_reminders(user["id"]):
        local = parse_utc(r["remind_at"]).astimezone(tz)
        if local.date() == today:
            due_today.append(f"#{r['id']} — {local:%I:%M %p} — {r['message']}")
    if due_today:
        lines.append("⏰ Reminders today:")
        lines.extend(f"  {d}" for d in due_today[:5])
    else:
        lines.append("⏰ No reminders today.")

    return lines


async def morning_routine(application: Application):
    for user in db.all_users():
        try:
            tz = user_tz(user)
            now = datetime.now(tz)

            if now.hour != MORNING_HOUR or now.minute > 1:
                continue
            if user.get("last_morning") == now.date().isoformat():
                continue

            weather = fetch_weather(user.get("city") or DEFAULT_CITY)
            greeting = random.choice(GREETINGS)
            summary = _day_summary(user, weather)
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
            print(f"Morning routine failed for user {user.get('id')}: {exc}")
