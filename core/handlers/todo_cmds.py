from telegram import Update
from telegram.ext import ContextTypes

from core.auth import current_user, restrict
from core.services import todos


@restrict
async def todo_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = await current_user(update)
    args = context.args
    if not args:
        await update.message.reply_text("Usage: /todo add|list|done|del|clear ...")
        return

    action = args[0].lower()

    if action == "add":
        title = " ".join(args[1:]).strip()
        if not title:
            await update.message.reply_text("Usage: /todo add <text>")
            return
        item = todos.add(user["id"], title)
        await update.message.reply_text(f"✅ Added task #{item['id']}: {title}")

    elif action == "list":
        items = todos.open_items(user["id"])
        if not items:
            await update.message.reply_text("No open tasks. 🎉")
            return
        lines = [f"#{t['id']} — {t['title']}" for t in items]
        await update.message.reply_text("*Open tasks:*\n" + "\n".join(lines), parse_mode="Markdown")

    elif action == "done":
        if len(args) < 2 or not args[1].isdigit():
            await update.message.reply_text("Usage: /todo done <id>")
            return
        ok = todos.complete(user["id"], int(args[1]))
        await update.message.reply_text("Marked done ✅" if ok else "Couldn't find that task.")

    elif action == "del":
        if len(args) < 2 or not args[1].isdigit():
            await update.message.reply_text("Usage: /todo del <id>")
            return
        ok = todos.delete(user["id"], int(args[1]))
        await update.message.reply_text("Deleted 🗑️" if ok else "Couldn't find that task.")

    elif action == "clear":
        count = todos.delete_all(user["id"])
        await update.message.reply_text(f"Deleted {count} todo(s). 🗑️")

    else:
        await update.message.reply_text("Usage: /todo add|list|done|del|clear ...")
