"""Scheduled daily pushes: noon check-in, evening check-in, weekly digest.

Each sweep runs every minute (cheap cron), matches users whose local time
hits the target hour, guards with a per-user stamp column so a missed or
repeated minute never double-sends.
"""
import logging
from datetime import datetime

from telegram.ext import Application

from core import db
from core.config import DIGEST_DAY, DIGEST_HOUR, EVENING_HOUR, NOON_HOUR
from core.services.reports import build_evening_summary, build_noon_summary, build_weekly_digest
from core.timeutil import user_tz

logger = logging.getLogger(__name__)


async def _sweep(application: Application, hour: int, stamp_column: str, render) -> None:
    for user in db.all_users():
        try:
            tz = user_tz(user)
            now_local = datetime.now(tz)
            if now_local.hour != hour:
                continue
            today_iso = now_local.date().isoformat()
            if user.get(stamp_column) == today_iso:
                continue

            await application.bot.send_message(
                chat_id=user["telegram_id"],
                text=render(user),
            )
            db.set_daily_stamp(user["id"], stamp_column, today_iso)
        except Exception as exc:
            logger.warning("Sweep %s failed for user %s: %s", stamp_column, user.get("id"), exc)


async def noon_sweep(application: Application) -> None:
    await _sweep(application, NOON_HOUR, "last_noon", build_noon_summary)


async def evening_sweep(application: Application) -> None:
    await _sweep(application, EVENING_HOUR, "last_evening", build_evening_summary)


async def weekly_digest_sweep(application: Application) -> None:
    for user in db.all_users():
        try:
            tz = user_tz(user)
            now_local = datetime.now(tz)
            if now_local.strftime("%a").lower() != DIGEST_DAY or now_local.hour != DIGEST_HOUR:
                continue
            iso_day = now_local.date().isoformat()
            if user.get("last_weekly_digest") == iso_day:
                continue
            await application.bot.send_message(
                chat_id=user["telegram_id"], text=build_weekly_digest(user)
            )
            db.set_daily_stamp(user["id"], "last_weekly_digest", iso_day)
        except Exception as exc:
            logger.warning("Weekly digest failed for user %s: %s", user.get("id"), exc)
