import json
import urllib.parse
import urllib.request

from datetime import datetime, timezone
from config import API_KEY, CHANNEL_IDS, DM_LOOKAHEAD_HOURS, LOOKAHEAD_HOURS, ORG

HOLODEX_LIVE_URL = "https://holodex.net/api/v2/live"

KARAOKE_WORDS = ["karaoke", "歌枠", "うたわく", "singing", "sing stream", "utawaku"]
UNARCHIVED_WORDS = [
    "unarchived", "unarchive", "no archive", "noarchive", "no-archive",
    "アーカイブなし", "アーカイブ無し", "アーカイブ残りません", "アーカイブは残りません",
    "ノーアーカイブ", "非アーカイブ", "アーカイブ残らない",
]

def fetch_streams() -> list[dict]:
    params = {
        "org": ORG,
        "type": "stream",
        "include": "description,mentions",
        "max_upcoming_hours": str(max(LOOKAHEAD_HOURS, DM_LOOKAHEAD_HOURS)),
    }
    url = f"{HOLODEX_LIVE_URL}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"X-APIKEY": API_KEY, "User-Agent": "hololive-tracker"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)

def contains_any(text: str, words: list[str]) -> bool:
    text = text.lower()
    return any(w.lower() in text for w in words)

def is_karaoke(video: dict) -> bool:
    if CHANNEL_IDS and video.get("channel", {}).get("id") not in CHANNEL_IDS:
        return False
    return contains_any(video.get("title", ""), KARAOKE_WORDS)

def is_unarchived(video: dict) -> bool:
    description = video.get("description", "") or ""
    return contains_any(video.get("title", ""), UNARCHIVED_WORDS) or contains_any(description, UNARCHIVED_WORDS)

def scheduled_start(video: dict) -> datetime | None:
    scheduled = video.get("start_scheduled")
    if not scheduled:
        return None
    return datetime.fromisoformat(scheduled.replace("Z", "+00:00"))

def is_long_running(video: dict, max_hours: int = 24) -> bool:
    """24/7 streams (e.g. 'ReGLOSS Station') that have been live longer than max_hours."""
    if video.get("status") != "live":
        return False
    started = video.get("start_actual") or video.get("start_scheduled")
    if not started:
        return False
    start = datetime.fromisoformat(started.replace("Z", "+00:00"))
    return (datetime.now(timezone.utc) - start).total_seconds() > max_hours * 3600

def starts_within(video: dict, minutes: int) -> bool:
    if video.get("status") == "live":
        return True
    start = scheduled_start(video)
    if start is None:
        return False
    return (start - datetime.now(timezone.utc)).total_seconds() <= minutes * 60


def starts_after(video: dict, hours: int) -> bool:
    start = scheduled_start(video)
    return video.get("status") != "live" and start is not None and \
        (start - datetime.now(timezone.utc)).total_seconds() > hours * 3600


def channel_name(video: dict) -> str:
    channel = video.get("channel", {})
    return channel.get("english_name") or channel.get("name") or "?"
