import json
import logging
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone

from bot import gcal, member_dms, push, slack_bot
from bot.config import (
    API_KEY, BOT_ENV, DOWNLOAD_DIR, LEAD_MINUTES, MAX_ATTEMPTS, ORG,
    POLL_SECONDS, RECORD, RECORD_ALL_KARAOKE, ROOT, STATE_FILE,
)
from bot.holodex import fetch_streams, is_karaoke, is_long_running, is_unarchived, starts_within
from bot.recorder import should_record, start_download

log = logging.getLogger("tracker")

def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"done": {}, "attempts": {}, "notified": {}, "notified_live": {}}

def save_state(state: dict) -> None:
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8") 
    tmp.replace(STATE_FILE)

def notify_channel(video: dict, state: dict) -> None:
    """Post an unarchived karaoke twice: when Holodex first lists it, and when it goes live (with a ping)."""
    vid = video["id"]
    live = video.get("status") == "live"
    if not is_unarchived(video) or vid in state["notified_live" if live else "notified"]:
        return
    if not slack_bot.notify_karaoke(video, should_record(video), ping=live):
        return
    now = datetime.now(timezone.utc).isoformat()
    state["notified"].setdefault(vid, now)
    if live:
        state["notified_live"][vid] = now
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
    if RECORD:
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

    state = load_state()
    state.setdefault("notified", {})
    state.setdefault("notified_live", {})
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

    version = git_version()
    log.info("Starting up, %s bot, version %s", BOT_ENV, version)
    log.info("Browser push: %s", push.status())
    log.info("Google Calendar: %s", gcal.status())
    if BOT_ENV != "prod":
        slack_bot.notify_startup(version)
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
            if not should_record(video) or vid in active or vid in state["done"]:
                continue
            if state["attempts"].get(vid, 0) >= MAX_ATTEMPTS:
                continue
            if starts_within(video, LEAD_MINUTES):
                active[vid] = start_download(video)

        try:
            gcal.sync_calendars(streams)
        except Exception as e:
            log.warning("Google Calendar sync failed: %s", e)

        for _ in range(POLL_SECONDS):
            if stopping:
                break
            time.sleep(1)

    for proc in active.values():
        proc.wait()
    save_state(state)

