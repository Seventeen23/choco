from telegram import Update
from telegram.ext import ContextTypes

from core.auth import current_user, restrict
from core.services import expenses
from core.timeutil import user_tz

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
            row = expenses.log(user["id"], args[1], category=args[2], note=" ".join(args[3:]))
        except ValueError as exc:
            await update.message.reply_text(str(exc).capitalize())
            return
        await update.message.reply_text(f"💸 Logged {row['amount']:.2f} under '{row['category']}'")

    elif action == "undo":
        row = expenses.undo_latest(user["id"])
        if row is None:
            await update.message.reply_text("No expenses to undo.")
            return
        await update.message.reply_text(f"Undone: removed {row['amount']:.2f} under '{row['category']}'")

    elif action in expenses.PERIODS:
        rows = expenses.summary_rows(user["id"], action, tz)
        if not rows:
            await update.message.reply_text(f"No expenses logged for {action}.")
            return
        total, cats = expenses.aggregate(rows)
        lines = [f"{cat}: {amt:.2f}" for cat, amt in cats]
        await update.message.reply_text(
            f"*Spending ({action}): {total:.2f}*\n" + "\n".join(lines), parse_mode="Markdown"
        )

    else:
        await update.message.reply_text(EXPENSE_USAGE)
