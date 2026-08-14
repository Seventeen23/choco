import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TELEGRAM_WEBHOOK_URL = os.getenv("TELEGRAM_WEBHOOK_URL", "").rstrip("/")
TELEGRAM_WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "change-me")

OPENROUTER_API_KEY = os.environ["OPENROUTER_API_KEY"]
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "openrouter/free")
OPENROUTER_APP_NAME = os.getenv("OPENROUTER_APP_NAME", "choco-bot")
OPENROUTER_SITE_URL = os.getenv("OPENROUTER_SITE_URL", "")

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_KEY"]

DEFAULT_TIMEZONE = os.getenv("DEFAULT_TIMEZONE", "UTC+8")

MORNING_HOUR = int(os.getenv("MORNING_HOUR", "7"))

ALLOWED_IDS = {
    int(x) for x in os.getenv("ALLOWED_IDS", "").split(",") if x.strip().isdigit()
}
ALLOWED_USERNAMES = {
    x.strip().lstrip("@").lower() for x in os.getenv("ALLOWED_USERNAMES", "").split(",") if x.strip()
}
