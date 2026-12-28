import json
import urllib.parse
import urllib.request

from datetime import datetime, timezone
from bot.config import API_KEY, CHANNEL_IDS, DM_LOOKAHEAD_HOURS, LOOKAHEAD_HOURS, ORG

HOLODEX_URL = "https://holodex.net/api/v2"

KARAOKE_WORDS = ["karaoke", "歌枠", "うたわく", "singing", "sing stream", "utawaku"]
UNARCHIVED_WORDS = [
    "unarchived", "unarchive", "no archive", "noarchive", "no-archive",
    "アーカイブなし", "アーカイブ無し", "アーカイブ残りません", "アーカイブは残りません",
    "ノーアーカイブ", "非アーカイブ", "アーカイブ残らない",
]
NOT_MEMBER_GROUPS = ("HOLOSTARS", "Official", "Misc", "mekPark")

def _get(path: str, params: dict) -> list[dict]:
    url = f"{HOLODEX_URL}/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"X-APIKEY": API_KEY, "User-Agent": "hololive-tracker"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)

def fetch_streams() -> list[dict]:
    return _get("live", {
        "org": ORG,
        "type": "stream",
        "include": "description,mentions",
        "max_upcoming_hours": str(max(LOOKAHEAD_HOURS, DM_LOOKAHEAD_HOURS)),
    })

def fetch_uploads() -> list[dict]:
    recent = _get("videos", {
        "org": ORG,
        "type": "stream",
        "status": "past",
        "include": "description,mentions,live_info",
        "sort": "available_at",
        "order": "desc",
        "limit": "50",
    })
    return [v for v in recent if video_type(v) in ("video", "short")]

def fetch_videos(video_ids: list[str]) -> list[dict]:
    return _get("videos", {"id": ",".join(video_ids), "include": "live_info", "limit": "50"})

def video_type(video: dict) -> str:
    topic = video.get("topic_id")
    if topic == "shorts":
        return "short"
    if video.get("status") not in ("live", "upcoming") and not video.get("start_scheduled"):
        return "video"
    return "premiere" if topic in ("Original_Song", "Music_Cover") else "livestream"

def parse_time(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))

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
    return parse_time(scheduled)

def is_long_running(video: dict, max_hours: int = 24) -> bool:
    if video.get("status") != "live":
        return False
    started = video.get("start_actual") or video.get("start_scheduled")
    if not started:
        return False
    start = parse_time(started)
    return (datetime.now(timezone.utc) - start).total_seconds() > max_hours * 3600

def starts_within(video: dict, minutes: int) -> bool:
    if video.get("status") == "live":
        return True
    start = scheduled_start(video)
    if start is None:
        return False
    return (start - datetime.now(timezone.utc)).total_seconds() <= minutes * 60


def is_member(channel: dict) -> bool:
    group = channel.get("suborg") or ""
    return channel.get("org") == ORG and not any(g in group for g in NOT_MEMBER_GROUPS)


def channel_name(video: dict) -> str:
    channel = video.get("channel", {})
    return channel.get("english_name") or channel.get("name") or "?"
