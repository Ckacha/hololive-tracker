import json
import logging
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone

from bot import gcal, mail, member_dms, push, slack_bot
from bot.config import API_KEY, BOT_ENV, ORG, POLL_SECONDS, ROOT, STATE_FILE
from bot.holodex import fetch_streams, is_karaoke, is_long_running, is_unarchived

log = logging.getLogger("tracker")

def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"notified_live": {}}

def save_state(state: dict) -> None:
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8") 
    tmp.replace(STATE_FILE)

def notify_channel(video: dict, state: dict) -> None:
    """Post an unarchived karaoke once, with a ping, when it goes live."""
    vid = video["id"]
    if video.get("status") != "live" or not is_unarchived(video) or vid in state["notified_live"]:
        return
    if not slack_bot.notify_karaoke(video, ping=True):
        return
    state["notified_live"][vid] = datetime.now(timezone.utc).isoformat()
    save_state(state)

def git_version() -> str:
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT, capture_output=True, text=True, timeout=5,
        ).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        commit = ""
    return commit or "unknown" 

def main() -> None:
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not API_KEY:
        sys.exit("HOLODEX_API_KEY is not set (put it in .env)")
    if "--test-slack" in sys.argv:
        sys.exit(0 if slack_bot.send_test_message() else "Slack post failed, see warning above")

    state = load_state()
    state.setdefault("notified_live", {})
    stopping = False

    def handle_stop(_signum, _frame):
        nonlocal stopping
        stopping = True
        log.info("Stopping")

    signal.signal(signal.SIGTERM, handle_stop)
    signal.signal(signal.SIGINT, handle_stop)

    version = git_version()
    log.info("Starting up, %s bot, version %s", BOT_ENV, version)
    log.info("Browser push: %s", push.status())
    log.info("Google Calendar: %s", gcal.status())
    log.info("Email: %s", mail.status())
    if BOT_ENV != "prod":
        slack_bot.notify_startup(version)
    log.info("Watching org=%s", ORG)

    while not stopping:
        try:
            streams = fetch_streams()
        except Exception as e:
            log.warning("Holodex fetch failed: %s", e)
            streams = []

        if slack_bot.SLACK_BOT_TOKEN:
            try:
                member_dms.notify_followers(streams)
            except Exception as e:
                log.warning("Member DMs failed: %s", e)

        for video in streams:
            vid = video.get("id")
            if not vid or is_long_running(video) or not is_karaoke(video):
                continue
            notify_channel(video, state)

        try:
            gcal.sync_calendars(streams)
        except Exception as e:
            log.warning("Google Calendar sync failed: %s", e)

        for _ in range(POLL_SECONDS):
            if stopping:
                break
            time.sleep(1)

    save_state(state)

