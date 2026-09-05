import os

from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TELEGRAM_WEBHOOK_URL = os.getenv("TELEGRAM_WEBHOOK_URL", "").rstrip("/")
TELEGRAM_WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "change-me")
# Public https URL of this deployment; enables the Mini App menu button.
TELEGRAM_WEBAPP_URL = os.getenv("TELEGRAM_WEBAPP_URL", "").rstrip("/")

# Shared secret for the desktop pet's token exchange (POST /app/api/pet-token).
# Empty disables the endpoint.
PET_API_SECRET = os.getenv("PET_API_SECRET", "")

OPENROUTER_API_KEY = os.environ["OPENROUTER_API_KEY"]
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "openrouter/free")
OPENROUTER_APP_NAME = os.getenv("OPENROUTER_APP_NAME", "choco-bot")
OPENROUTER_SITE_URL = os.getenv("OPENROUTER_SITE_URL", "")

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
# SAMBANOVA_API_KEY = os.getenv("SAMBANOVA_API_KEY", "")

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_KEY"]

DEFAULT_TIMEZONE = os.getenv("DEFAULT_TIMEZONE", "UTC+8")

DEFAULT_CITY = os.getenv("DEFAULT_CITY", "Davao")

MORNING_HOUR = int(os.getenv("MORNING_HOUR", "7"))

# --- Check-ins & digest ---
NOON_HOUR = int(os.getenv("NOON_HOUR", "12"))
EVENING_HOUR = int(os.getenv("EVENING_HOUR", "21"))
DIGEST_DAY = os.getenv("DIGEST_DAY", "sun")
DIGEST_HOUR = int(os.getenv("DIGEST_HOUR", "20"))

# --- AI chat ---
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "700"))
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.7"))
HISTORY_LIMIT = int(os.getenv("HISTORY_LIMIT", "20"))
MAX_TOOL_ROUNDS = int(os.getenv("MAX_TOOL_ROUNDS", "8"))
MODEL_DISCOVERY_TTL = int(os.getenv("MODEL_DISCOVERY_TTL", str(6 * 3600)))

# --- Ops ---
KEEPALIVE_INTERVAL = int(os.getenv("KEEPALIVE_INTERVAL", "240"))

ALLOWED_IDS = {
    int(x) for x in os.getenv("ALLOWED_IDS", "").split(",") if x.strip().isdigit()
}
ALLOWED_USERNAMES = {
    x.strip().lstrip("@").lower() for x in os.getenv("ALLOWED_USERNAMES", "").split(",") if x.strip()
}
