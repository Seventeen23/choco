from datetime import datetime, timedelta, timezone as dt_timezone

from telegram import Update
from telegram.ext import ContextTypes

from core import db
from core.auth import current_user, restrict
from core.timezone import user_tz

EXPENSE_USAGE = "Usage: /expense add <amount> <category> [note] | /expense today|week|month | /expense undo"


@restrict
async def expense_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = await current_user(update)
    tz = user_tz(user)
    args = context.args
    if not args:
        await update.message.reply_text(EXPENSE_USAGE)
        return

    action = args[0].lower()

    if action == "add":
        if len(args) < 3:
            await update.message.reply_text("Usage: /expense add <amount> <category> [note]")
            return
        try:
            amount = float(args[1])
        except ValueError:
            await update.message.reply_text("Amount must be a number.")
            return
        if amount <= 0:
            await update.message.reply_text("Amount must be positive.")
            return
        category = args[2]
        note = " ".join(args[3:]) or None
        db.add_expense(user["id"], amount, category, note)
        await update.message.reply_text(f"💸 Logged {amount:.2f} under '{category}'")

    elif action == "undo":
        latest = db.latest_expenses(user["id"], 1)
        if not latest:
            await update.message.reply_text("No expenses to undo.")
            return
        row = latest[0]
        db.delete_expense(user["id"], row["id"])
        await update.message.reply_text(f"Undone: removed {row['amount']:.2f} under '{row['category']}'")

    elif action in ("today", "week", "month"):
        now_local = datetime.now(tz)
        since_local = {
            "today": now_local.replace(hour=0, minute=0, second=0, microsecond=0),
            "week": now_local - timedelta(days=7),
            "month": now_local - timedelta(days=30),
        }[action]
        since = since_local.astimezone(dt_timezone.utc)
        rows = db.expense_summary(user["id"], since)
        if not rows:
            await update.message.reply_text(f"No expenses logged for {action}.")
            return
        total = sum(r["amount"] for r in rows)
        by_cat: dict[str, float] = {}
        for r in rows:
            by_cat[r["category"]] = by_cat.get(r["category"], 0) + r["amount"]
        lines = [f"{cat}: {amt:.2f}" for cat, amt in sorted(by_cat.items(), key=lambda x: -x[1])]
        await update.message.reply_text(
            f"*Spending ({action}): {total:.2f}*\n" + "\n".join(lines), parse_mode="Markdown"
        )

    else:
        await update.message.reply_text(EXPENSE_USAGE)
