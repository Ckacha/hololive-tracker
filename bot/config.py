import os
from pathlib import Path

def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))

ROOT = Path(__file__).parent.parent  # the project folder, one up from bot/

load_dotenv(ROOT / ".env")

API_KEY = os.environ.get("HOLODEX_API_KEY", "")
ORG = os.environ.get("ORG", "Hololive")
DOWNLOAD_DIR = Path(os.environ.get("DOWNLOAD_DIR", "./downloads")).expanduser()
STATE_FILE = Path(os.environ.get("STATE_FILE", "./state.json")).expanduser()
POLL_SECONDS = int(os.environ.get("POLL_SECONDS", "120"))
LEAD_MINUTES = int(os.environ.get("LEAD_MINUTES", "10"))
RECORD = os.environ.get("RECORD", "false").lower() == "true"
RECORD_ALL_KARAOKE = os.environ.get("RECORD_ALL_KARAOKE", "false").lower() == "true"
COOKIES_FILE = os.environ.get("COOKIES_FILE", "")
MAX_ATTEMPTS = int(os.environ.get("MAX_ATTEMPTS", "3"))
CHANNEL_IDS = {c.strip() for c in os.environ.get("CHANNEL_IDS", "").split(",") if c.strip()}
LOOKAHEAD_HOURS = int(os.environ.get("LOOKAHEAD_HOURS", "48"))
BOT_ENV = os.environ.get("BOT_ENV", "prod").lower()
DB_FILE = ROOT / os.environ.get("DB_FILE", "tracker.db")
DM_LOOKAHEAD_HOURS = 7 * 24

def _env_setting(name: str) -> str:
    value = os.environ.get(f"{BOT_ENV.upper()}_{name}", "")
    if not value and BOT_ENV == "prod":
        value = os.environ.get(name, "")
    return value

SLACK_BOT_TOKEN = _env_setting("SLACK_BOT_TOKEN")
SLACK_CHANNEL = _env_setting("SLACK_CHANNEL")
SLACK_SIGNING_SECRET = _env_setting("SLACK_SIGNING_SECRET")
SLACK_PING_GROUP = _env_setting("SLACK_PING_GROUP")
SITE_URL = _env_setting("SITE_URL").rstrip("/")
VAPID_PRIVATE_KEY = _env_setting("VAPID_PRIVATE_KEY")
GOOGLE_CLIENT_ID = _env_setting("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = _env_setting("GOOGLE_CLIENT_SECRET")
RESEND_API_KEY = _env_setting("RESEND_API_KEY")
EMAIL_FROM = _env_setting("EMAIL_FROM")
