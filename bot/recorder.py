import logging
import subprocess

from bot.config import COOKIES_FILE, DOWNLOAD_DIR, RECORD, RECORD_ALL_KARAOKE
from bot.holodex import channel_name, is_karaoke, is_unarchived

log = logging.getLogger("tracker")

def should_record(video: dict) -> bool:
    return RECORD and is_karaoke(video) and (RECORD_ALL_KARAOKE or is_unarchived(video))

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
