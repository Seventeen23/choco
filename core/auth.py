from functools import wraps

from telegram import Update
from telegram.ext import ContextTypes

from core import db
from core.config import ALLOWED_IDS, ALLOWED_USERNAMES


def _is_allowed(user) -> bool:
    if not ALLOWED_IDS and not ALLOWED_USERNAMES:
        return True
    return user.id in ALLOWED_IDS or (user.username or "").lower() in ALLOWED_USERNAMES


def restrict(func):
    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user
        if not _is_allowed(user):
            # effective_message also covers edited messages / channel posts,
            # where update.message is None.
            if update.effective_message is not None:
                await update.effective_message.reply_text("You're not allowed to use this bot.")
            return
        return await func(update, context)

    return wrapper


async def current_user(update: Update) -> dict:
    tg_user = update.effective_user
    return db.get_or_create_user(tg_user.id, tg_user.full_name)
