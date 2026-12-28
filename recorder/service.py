import logging
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone

from bot.config import (
    API_KEY, DOWNLOAD_DIR, LEAD_MINUTES, LOW_SPACE_GB, MAX_ATTEMPTS, MIN_FREE_GB, ORG, OWNER_SLACK_ID,
    POLL_SECONDS, ROOT, SLACK_BOT_TOKEN, YTDLP_PATH,
)
from bot.holodex import channel_name, fetch_streams, is_long_running, is_member, is_unarchived, starts_within
from bot.slack_bot import post_message
from recorder.job import STATE_FILE, has_started, missing_tools, read_json, work_dir, write_json

log = logging.getLogger("recorder")

CHECK_SECONDS = 10  
UPDATE_SECONDS = 24 * 3600
RUNNING_STATES = {"active", "activating", "deactivating", "reloading"}
_children: dict[str, subprocess.Popen] = {}  


def load_state() -> dict:
    empty = {"done": {}, "attempts": {}, "recordings": {}, "unsent": [], "low_space": False}
    return empty | (read_json(STATE_FILE) if STATE_FILE.exists() else {})

def escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def tell(state: dict, text: str) -> None:
    state["unsent"] = [*state["unsent"], text][-50:]
    send_queued(state)


def tell_about(vid: str, state: dict, text: str) -> None:
    rec = state["recordings"][vid]
    tell(state, f"{text}\n{escape(rec['channel'])}: <https://www.youtube.com/watch?v={vid}|{escape(rec['title'])}>")

def send_queued(state: dict) -> None:
    while state["unsent"]:
        if not post_message({"channel": OWNER_SLACK_ID, "text": state["unsent"][0], "unfurl_links": False}):
            return
        state["unsent"].pop(0)

def free_gb() -> float:
    return shutil.disk_usage(DOWNLOAD_DIR).free / 1e9

def check_space(state: dict) -> None:
    free = free_gb()
    if free < LOW_SPACE_GB and not state["low_space"]:
        state["low_space"] = True
        tell(state, f":warning: Only {free:.0f} GB left on the server!!! Transfer soon vro. "
                    f"New recordings stop below {MIN_FREE_GB} GB.")
    elif free > LOW_SPACE_GB + 10:  
        state["low_space"] = False

def has_systemd() -> bool:
    return bool(shutil.which("systemd-run") and os.environ.get("XDG_RUNTIME_DIR"))

def unit(vid: str) -> str:
    return f"holo-recording-{vid}.service"

def launch(vid: str) -> None:
    cmd = [sys.executable, "-m", "recorder.job", vid]
    if not has_systemd():
        _children[vid] = subprocess.Popen(cmd, cwd=ROOT)
        return
    subprocess.run([
        "systemd-run", "--user", "--quiet", "--collect", f"--unit={unit(vid)}",
        f"--working-directory={ROOT}",
        "--property=KillSignal=SIGINT", "--property=TimeoutStopSec=180",
        *cmd,
    ], check=True, capture_output=True, text=True, timeout=30)


def is_running(vid: str) -> bool:
    if not has_systemd():
        child = _children.get(vid)
        return child is not None and child.poll() is None
    shown = subprocess.run(
        ["systemctl", "--user", "show", "--property=ActiveState", "--value", unit(vid)],
        check=True, capture_output=True, text=True, timeout=30,
    )
    return shown.stdout.strip() in RUNNING_STATES

def start(video: dict, state: dict) -> None:
    vid = video["id"]
    info = {"channel": channel_name(video), "title": video.get("title") or vid}
    rec = state["recordings"][vid] = {**state["recordings"].get(vid, {}), **info, "status": "retrying"}
    try:
        if not is_running(vid): 
            if free_gb() < MIN_FREE_GB:
                problem(vid, state, "the server is out of space")
                return
            folder = work_dir(vid)
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "result.json").unlink(missing_ok=True)
            write_json(folder / "info.json", info)
            launch(vid)
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("Couldn't start %s: %s %s", vid, e, getattr(e, "stderr", "") or "")
        problem(vid, state, "the recording job couldn't start")
        return
    rec["status"] = "running"
    log.info("START %s | %s | %s", vid, info["channel"], info["title"])


def problem(vid: str, state: dict, reason: str) -> None:
    rec = state["recordings"][vid]
    log.warning("PROBLEM %s: %s (see _logs/%s.log)", vid, reason, vid)
    if rec.get("error") != reason:
        rec["error"] = reason
        tell_about(vid, state, f":x: Recording problem: {reason}. I'll try again while the stream is live.")


def length(seconds: float) -> str:
    hours, minutes = divmod(round(seconds / 60), 60)
    return f"{hours}h {minutes}m" if hours else f"{minutes}m"


def storage(result: dict) -> str:
    return f"{result['bytes'] / 1e9:.1f} GB. {free_gb():.0f} GB left."


def check_job(vid: str, state: dict) -> None:
    rec = state["recordings"][vid]
    running = is_running(vid)
    path = work_dir(vid) / "result.json"
    if path.exists():
        result = read_json(path)
    elif running:
        if not rec.get("announced") and has_started(vid):
            rec["announced"] = True
            tell_about(vid, state, f":red_circle: Recording started on hakos. {free_gb():.0f} GB free.")
        return
    else:
        result = {"status": "failed", "error": "it was stopped before it finished"}

    if result["status"] == "saved":
        size = f"It's {length(result['seconds'])} long and took {storage(result)}"
        log.info("SAVED %s | %s | %s", vid, result["file"], size)
        tell_about(vid, state, f":white_check_mark: Recording finished on hakos. {size}")
        finish(vid, state)
        shutil.rmtree(work_dir(vid), ignore_errors=True) 
        return

    state["attempts"][vid] = state["attempts"].get(vid, 0) + 1
    rec["status"] = "retrying"
    if result["status"] == "short":
        rec["has_part"] = True
        part = f"{length(result['seconds'])} of about {length(result['expected'])}"
        log.warning("SHORT %s | %s | %s", vid, result["file"], part)
        tell_about(vid, state, f":warning: Only part of the stream was recorded ({part}). I kept that part, it took {storage(result)}")
    else:
        problem(vid, state, result["error"])


def finish(vid: str, state: dict) -> None:
    state["done"][vid] = datetime.now(timezone.utc).isoformat()
    del state["recordings"][vid]


def give_up(vid: str, state: dict) -> None:
    rec = state["recordings"][vid]
    log.warning("GAVE UP on %s", vid)
    if not rec.get("has_part"):
        tell_about(vid, state, f":x: Couldn't record this stream: {rec.get('error', 'it never started')}")
    finish(vid, state)


def check_jobs(state: dict) -> None:
    for vid in list(state["recordings"]):
        if state["recordings"][vid]["status"] != "running":
            continue
        try:
            check_job(vid, state)
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            log.warning("Couldn't check %s: %s", vid, e)


def check_streams(streams: list[dict], state: dict) -> None:
    recordings = state["recordings"]
    by_id = {v["id"]: v for v in streams if v.get("id")}
    for vid in list(recordings):
        out_of_tries = state["attempts"].get(vid, 0) >= MAX_ATTEMPTS
        if recordings[vid]["status"] == "retrying" and (vid not in by_id or out_of_tries):
            give_up(vid, state)

    for vid, video in by_id.items():
        if vid in state["done"] or not is_unarchived(video) or not is_member(video.get("channel", {})) or is_long_running(video):
            continue
        rec = recordings.get(vid)
        if rec and (rec["status"] == "running" or video.get("status") != "live"):
            continue 
        if starts_within(video, LEAD_MINUTES):
            start(video, state)

def update_ytdlp() -> None:
    try:
        out = subprocess.run([YTDLP_PATH, "-U"], capture_output=True, text=True, timeout=120)
        log.info("yt-dlp update: %s", (out.stdout.strip() or out.stderr.strip()).splitlines()[-1:])
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("yt-dlp update failed: %s", e)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    needed = {"HOLODEX_API_KEY": API_KEY, "SLACK_BOT_TOKEN": SLACK_BOT_TOKEN, "OWNER_SLACK_ID": OWNER_SLACK_ID}
    missing = [name for name, value in needed.items() if not value] + missing_tools()
    if missing:
        sys.exit(f"Can't record, missing: {', '.join(missing)}")
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

    stopping = False

    def handle_stop(_signum, _frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, handle_stop)
    signal.signal(signal.SIGINT, handle_stop)

    state = load_state()
    log.info("Recording unarchived streams, org=%s, dir=%s, %.0f GB free", ORG, DOWNLOAD_DIR, free_gb())
    next_poll = next_update = 0.0
    while not stopping:
        check_jobs(state)
        if time.monotonic() >= next_update and not state["recordings"]:
            update_ytdlp()
            next_update = time.monotonic() + UPDATE_SECONDS
        if time.monotonic() >= next_poll:
            next_poll = time.monotonic() + POLL_SECONDS
            send_queued(state)
            check_space(state)
            try:
                streams = fetch_streams()
            except Exception as e:
                log.warning("Holodex fetch failed: %s", e)
            else:
                check_streams(streams, state)
        write_json(STATE_FILE, state)
        for _ in range(CHECK_SECONDS):
            if stopping:
                break
            time.sleep(1)
    log.info("Stopping; %d recording(s) carry on by themselves", len(state["recordings"]))


if __name__ == "__main__":
    main()
