import json
import logging
import urllib.request

from datetime import datetime, timedelta, timezone
from bot.config import BOT_ENV, SLACK_BOT_TOKEN, SLACK_CHANNEL, SLACK_PING_GROUP
from bot.holodex import channel_name, fetch_streams, is_long_running, is_unarchived, scheduled_start

log = logging.getLogger("tracker")

def enabled() -> bool:
    return bool(SLACK_BOT_TOKEN and SLACK_CHANNEL)

def to_eastern(dt: datetime) -> tuple[datetime, str]:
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

def build_karaoke_message(video: dict, will_record: bool, ping: bool) -> dict:
    url = f"https://www.youtube.com/watch?v={video['id']}"
    member = channel_name(video)
    title = video.get("title") or url
    kind = "Unarchived karaoke" if is_unarchived(video) else "Karaoke"
    when = format_when(video)
    text = f":microphone: {kind}: *{member}*\n*When:* {when}\n<{url}|{title}>"
    if will_record:
        text += "\n:red_circle: Will be recorded"
    if ping and SLACK_PING_GROUP:
        text = f"<!subteam^{SLACK_PING_GROUP}>\n{text}"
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

def post_message(payload: dict) -> bool:
    body = json.dumps(payload).encode()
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
    return True

def notify_karaoke(video: dict, will_record: bool, ping: bool = False) -> bool:
    if not enabled():
        return True
    if not post_message(build_karaoke_message(video, will_record, ping)):
        return False
    log.info("SLACK %s", video["id"])
    return True 

def notify_startup(version: str) -> bool:
    if not enabled():
        return True
    return post_message({
        "channel": SLACK_CHANNEL,
        "text": f":large_green_circle: Started up ({BOT_ENV}), version `{version}`",
        "unfurl_links": False,
    })

def send_test_message() -> bool:
    if not enabled():
        raise SystemExit("SLACK_BOT_TOKEN and SLACK_CHANNEL must be set in .env")
    streams = fetch_streams()
    if not streams:
        raise SystemExit("Holodex returned no streams to test with")
    now = datetime.now(timezone.utc)
    upcoming = [v for v in streams if (scheduled_start(v) or now) > now]
    candidates = upcoming or [v for v in streams if not is_long_running(v)] or streams
    video = min(candidates, key=lambda v: scheduled_start(v) or now)
    return notify_karaoke(video, will_record=False)