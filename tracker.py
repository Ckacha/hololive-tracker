import json
import logging
import os
import signal
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HOLODEX_LIVE_URL = "https://holodex.net/api/v2/live"

KARAOKE_WORDS = ["karaoke", "歌枠", "うたわく", "singing", "sing stream", "utawaku"]
UNARCHIVED_WORDS = [
    "unarchived", "unarchive", "no archive", "noarchive", "no-archive",
    "アーカイブなし", "アーカイブ無し", "アーカイブ残りません", "アーカイブは残りません",
    "ノーアーカイブ", "非アーカイブ", "アーカイブ残らない",
]

def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_dotenv(Path(__file__).with_name(".env"))

API_KEY = os.environ.get("HOLODEX_API_KEY", "")
ORG = os.environ.get("ORG", "Hololive")
DOWNLOAD_DIR = Path(os.environ.get("DOWNLOAD_DIR", "./downloads")).expanduser()
STATE_FILE = Path(os.environ.get("STATE_FILE", "./state.json")).expanduser()
POLL_SECONDS = int(os.environ.get("POLL_SECONDS", "120"))
LEAD_MINUTES = int(os.environ.get("LEAD_MINUTES", "10"))
RECORD = os.environ.get("RECORD", "true").lower() == "true"
RECORD_ALL_KARAOKE = os.environ.get("RECORD_ALL_KARAOKE", "false").lower() == "true"
COOKIES_FILE = os.environ.get("COOKIES_FILE", "")
MAX_ATTEMPTS = int(os.environ.get("MAX_ATTEMPTS", "3"))
CHANNEL_IDS = {c.strip() for c in os.environ.get("CHANNEL_IDS", "").split(",") if c.strip()}
SLACK_BOT_TOKEN = os.environ.get("SLACK_BOT_TOKEN", "")
SLACK_CHANNEL = os.environ.get("SLACK_CHANNEL", "")
LOOKAHEAD_HOURS = int(os.environ.get("LOOKAHEAD_HOURS", "48"))

log = logging.getLogger("tracker")

def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"done": {}, "attempts": {}, "notified": {}}

def save_state(state: dict) -> None:
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(STATE_FILE)

def fetch_streams() -> list[dict]:
    params = {
        "org": ORG,
        "type": "stream",
        "include": "description",
        "max_upcoming_hours": str(LOOKAHEAD_HOURS),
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
    return video.get("topic_id") == "singing" or contains_any(video.get("title", ""), KARAOKE_WORDS)


def is_unarchived(video: dict) -> bool:
    description = video.get("description", "") or ""
    return contains_any(video.get("title", ""), UNARCHIVED_WORDS) or contains_any(description, UNARCHIVED_WORDS)


def should_record(video: dict) -> bool:
    """Only unarchived karaoke gets downloaded (or all karaoke with RECORD_ALL_KARAOKE)."""
    return RECORD and is_karaoke(video) and (RECORD_ALL_KARAOKE or is_unarchived(video))


def scheduled_start(video: dict) -> datetime | None:
    scheduled = video.get("start_scheduled")
    if not scheduled:
        return None
    return datetime.fromisoformat(scheduled.replace("Z", "+00:00"))


def starts_within(video: dict, minutes: int) -> bool:
    if video.get("status") == "live":
        return True
    start = scheduled_start(video)
    if start is None:
        return False
    return (start - datetime.now(timezone.utc)).total_seconds() <= minutes * 60


def channel_name(video: dict) -> str:
    channel = video.get("channel", {})
    return channel.get("english_name") or channel.get("name") or "?"

def to_eastern(dt: datetime) -> tuple[datetime, str]:
    """US Eastern time without needing tzdata (Windows Python lacks it).
    DST runs from the 2nd Sunday of March 2:00 to the 1st Sunday of November 2:00 local."""
    march1 = datetime(dt.year, 3, 1, tzinfo=timezone.utc)
    nov1 = datetime(dt.year, 11, 1, tzinfo=timezone.utc)
    dst_start = march1 + timedelta(days=(6 - march1.weekday()) % 7 + 7, hours=7)  
    dst_end = nov1 + timedelta(days=(6 - nov1.weekday()) % 7, hours=6)  
    if dst_start <= dt < dst_end:
        return dt.astimezone(timezone(timedelta(hours=-4))), "EDT"
    return dt.astimezone(timezone(timedelta(hours=-5))), "EST"


def format_when(video: dict) -> str:
    start = scheduled_start(video)
    if video.get("status") == "live" or start is None:
        return "*LIVE NOW*"
    local, zone = to_eastern(start)
    hour = local.strftime("%I").lstrip("0")
    stamp = f"{local:%a %b} {local.day}, {hour}:{local:%M %p} {zone}"
    mins = int((start - datetime.now(timezone.utc)).total_seconds() // 60)
    if mins <= 0:
        return f"{stamp} (starting now)"
    hours, mins = divmod(mins, 60)
    return f"{stamp} (in {hours}h {mins}m)" if hours else f"{stamp} (in {mins}m)"


def build_slack_message(video: dict) -> dict:
    url = f"https://www.youtube.com/watch?v={video['id']}"
    member = channel_name(video)
    title = video.get("title") or url
    kind = "Unarchived karaoke" if is_unarchived(video) else "Karaoke"
    when = format_when(video)
    text = f":microphone: {kind}: *{member}*\n*When:* {when}\n<{url}|{title}>"
    if should_record(video):
        text += "\n:red_circle: Will be recorded"
    return {
        "channel": SLACK_CHANNEL,
        "text": f"{kind}: {member}, {when}",  
        "blocks": [
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": text},
                "accessory": {
                    "type": "image",
                    "image_url": f"https://i.ytimg.com/vi/{video['id']}/hqdefault.jpg",
                    "alt_text": title,
                },
            }
        ],
        "unfurl_links": False,
    }


def notify_slack(video: dict) -> bool:
    if not (SLACK_BOT_TOKEN and SLACK_CHANNEL):
        return True
    body = json.dumps(build_slack_message(video)).encode()
    req = urllib.request.Request(
        "https://slack.com/api/chat.postMessage",
        data=body,
        headers={"Authorization": f"Bearer {SLACK_BOT_TOKEN}", "Content-Type": "application/json; charset=utf-8"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.load(resp)
    except Exception as e:
        log.warning("Slack post failed: %s", e)
        return False
    if not result.get("ok"):
        log.warning("Slack post failed: %s", result.get("error"))
        return False
    log.info("SLACK %s", video["id"])
    return True

def start_download(video: dict) -> subprocess.Popen:
    vid = video["id"]
    logs_dir = DOWNLOAD_DIR / "_logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        "yt-dlp",
        "--live-from-start",
        "--wait-for-video", "30",
        "--embed-metadata",
        "--embed-thumbnail",
        "--no-progress",
        "-o", str(DOWNLOAD_DIR / "%(channel)s" / "%(upload_date)s %(title)s [%(id)s].%(ext)s"),
    ]
    if COOKIES_FILE:
        cmd += ["--cookies", COOKIES_FILE]
    cmd.append(f"https://www.youtube.com/watch?v={vid}")
    logfile = open(logs_dir / f"{vid}.log", "ab")
    log.info("START %s | %s | %s", vid, channel_name(video), video.get("title"))
    return subprocess.Popen(cmd, stdout=logfile, stderr=subprocess.STDOUT)

def slack_test() -> None:
    if not (SLACK_BOT_TOKEN and SLACK_CHANNEL):
        sys.exit("SLACK_BOT_TOKEN and SLACK_CHANNEL must be set in .env")
    streams = fetch_streams()
    if not streams:
        sys.exit("Holodex returned no streams to test with")
    upcoming = [v for v in streams if scheduled_start(v)]
    video = min(upcoming, key=scheduled_start) if upcoming else streams[0]
    sys.exit(0 if notify_slack(video) else "Slack post failed, see warning above")


def main() -> None:
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not API_KEY:
        sys.exit("HOLODEX_API_KEY is not set (put it in .env)")
    if "--test-slack" in sys.argv:
        slack_test()
    if RECORD:
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

    state = load_state()
    state.setdefault("notified", {})
    active: dict[str, subprocess.Popen] = {}
    stopping = False

    def handle_stop(_signum, _frame):
        nonlocal stopping
        stopping = True
        log.info("Stopping; letting %d download(s) finish up", len(active))
        for p in active.values():
            p.send_signal(signal.SIGINT)

    signal.signal(signal.SIGTERM, handle_stop)
    signal.signal(signal.SIGINT, handle_stop)

    if RECORD:
        log.info("Watching org=%s, dir=%s, record_all_karaoke=%s", ORG, DOWNLOAD_DIR, RECORD_ALL_KARAOKE)
    else:
        log.info("Watching org=%s, Slack notifications only (RECORD=false)", ORG)

    while not stopping:
        for vid, proc in list(active.items()):
            code = proc.poll()
            if code is None:
                continue
            del active[vid]
            if code == 0:
                state["done"][vid] = datetime.now(timezone.utc).isoformat()
                log.info("DONE  %s", vid)
            else:
                state["attempts"][vid] = state["attempts"].get(vid, 0) + 1
                log.warning("FAIL  %s exit=%s attempt=%d (see _logs/%s.log)", vid, code, state["attempts"][vid], vid)
            save_state(state)

        try:
            streams = fetch_streams()
        except Exception as e: 
            log.warning("Holodex fetch failed: %s", e)
            streams = []

        for video in streams:
            vid = video.get("id")
            if not vid or not is_karaoke(video):
                continue
            if vid not in state["notified"]:
                if notify_slack(video):
                    state["notified"][vid] = datetime.now(timezone.utc).isoformat()
                    save_state(state)
            if not should_record(video) or vid in active or vid in state["done"]:
                continue
            if state["attempts"].get(vid, 0) >= MAX_ATTEMPTS:
                continue
            if starts_within(video, LEAD_MINUTES):
                active[vid] = start_download(video)

        for _ in range(POLL_SECONDS):
            if stopping:
                break
            time.sleep(1)

    for proc in active.values():
        proc.wait()
    save_state(state)


if __name__ == "__main__":
    main()
