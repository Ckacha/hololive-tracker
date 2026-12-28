import hashlib
import json
import re
import shutil
import signal
import subprocess
import sys
import time
import traceback

from datetime import datetime, timedelta, timezone
from pathlib import Path

from bot.config import COOKIES_FILE, DOWNLOAD_DIR, FFMPEG_DIR, NODE_PATH, YTDLP_PATH
from bot.holodex import fetch_videos, parse_time

STATE_FILE = DOWNLOAD_DIR / "_recorder.json" 
VIDEO_TYPES = {".mkv", ".mp4", ".webm"}
CHECK_EVERY = 60 
STUCK_AFTER = timedelta(minutes=10) 
HALF_MERGED = re.compile(r"\.f\d+(-\w+)?\.\w+$|\.temp\.\w+$") 


def tool(name: str) -> str:
    return str(Path(FFMPEG_DIR).expanduser() / name) if FFMPEG_DIR else name


def missing_tools() -> list[str]:
    needed = {"yt-dlp": YTDLP_PATH, "ffmpeg": tool("ffmpeg"), "ffprobe": tool("ffprobe"), "node": NODE_PATH}
    return [name for name, path in needed.items() if not shutil.which(path)]


def work_dir(vid: str) -> Path:
    return DOWNLOAD_DIR / "_recording" / vid


def has_started(vid: str) -> bool:
    folder = work_dir(vid)
    return folder.exists() and any(".part" in f.name or f.suffix in VIDEO_TYPES for f in folder.iterdir())


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def clean_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(". ") or "Unknown"


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def download(vid: str) -> int:
    node = shutil.which(NODE_PATH)
    member = clean_name(read_json(work_dir(vid) / "info.json")["channel"]).replace("%", "%%")
    cmd = [
        YTDLP_PATH,
        "--live-from-start",
        "--wait-for-video", "30-60",
        "--embed-metadata",
        "--embed-thumbnail",
        "--merge-output-format", "mkv",
        "--windows-filenames",  
        "--no-progress",
        "-P", str(work_dir(vid)),
        "-o", f"%(release_date,upload_date)s {member} - %(title).120B [%(id)s].%(ext)s",
    ]
    if node:
        cmd += ["--js-runtimes", f"node:{node}"]
    if FFMPEG_DIR:
        cmd += ["--ffmpeg-location", str(Path(FFMPEG_DIR).expanduser())]
    if COOKIES_FILE:
        cmd += ["--cookies", COOKIES_FILE]
    cmd.append(f"https://www.youtube.com/watch?v={vid}")
    logs = DOWNLOAD_DIR / "_logs"
    logs.mkdir(parents=True, exist_ok=True)
    started = datetime.now(timezone.utc)
    with open(logs / f"{vid}.log", "ab") as logfile:
        process = subprocess.Popen(cmd, stdout=logfile, stderr=subprocess.STDOUT)
        while True:
            try:
                return process.wait(CHECK_EVERY)
            except subprocess.TimeoutExpired:
                if is_stuck(vid, started):
                    process.terminate()


def is_stuck(vid: str, started: datetime) -> bool:
    if has_started(vid):
        return False
    try:
        found = fetch_videos([vid])
    except Exception:
        return False
    if not found or found[0].get("status") not in ("live", "upcoming"):
        return True  
    info = found[0]
    if not info.get("start_actual"):
        return False
    trying_since = max(started, parse_time(info["start_actual"]))
    return datetime.now(timezone.utc) - trying_since > STUCK_AFTER


def why_nothing(vid: str) -> str:
    log = (DOWNLOAD_DIR / "_logs" / f"{vid}.log").read_text(encoding="utf-8", errors="replace")[-20000:]
    if "not a bot" in log:
        return "YouTube asked the server to sign in, it needs newer cookies"
    if "members-only" in log or "Join this channel" in log:
        return "it's members-only"
    return "yt-dlp didn't produce a video"


def find_video(folder: Path) -> Path | None:
    files = [f for f in folder.iterdir() if f.suffix in VIDEO_TYPES and not HALF_MERGED.search(f.name)]
    return max(files, key=lambda f: f.stat().st_size, default=None)


def read_length(video: Path) -> float:
    out = subprocess.run(
        [tool("ffprobe"), "-v", "error", "-show_entries", "format=duration:stream=codec_type:stream_disposition=attached_pic",
         "-of", "json", str(video)],
        capture_output=True, text=True, encoding="utf-8",
    )
    if out.returncode != 0:
        return 0
    data = json.loads(out.stdout)
    kinds = {s.get("codec_type") for s in data.get("streams", []) if not s.get("disposition", {}).get("attached_pic")}
    if not {"video", "audio"} <= kinds:
        return 0
    return float(data.get("format", {}).get("duration") or 0)


def plays_at(video: Path, second: float) -> bool:
    out = subprocess.run(
        [tool("ffmpeg"), "-v", "error", "-ss", f"{second:.2f}", "-i", str(video), "-t", "3",
         "-map", "0:V:0", "-map", "0:a:0", "-f", "framecrc", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    streams = {line.split(",")[0].strip() for line in out.stdout.splitlines() if line and not line.startswith("#")}
    return {"0", "1"} <= streams


def expected_length(vid: str, stopped: datetime) -> float | None:
    try:
        info = fetch_videos([vid])[0]
        start = parse_time(info["start_actual"])
        end = parse_time(info["end_actual"]) if info.get("end_actual") else stopped
    except Exception as e:
        print(f"Couldn't look up the stream's length: {e}", file=sys.stderr)
        return None
    return (end - start).total_seconds()


def is_short(seconds: float, expected: float | None) -> bool:
    return expected is not None and expected - seconds > max(600, expected * 0.1)


def sha256(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def store(vid: str, video: Path) -> dict:
    details = {"bytes": video.stat().st_size, "sha256": sha256(video)}
    target, record, copy = DOWNLOAD_DIR / video.name, DOWNLOAD_DIR / "_finished" / f"{vid}.json", 1
    while target.exists() or record.exists():
        copy += 1
        target = DOWNLOAD_DIR / f"{video.stem} ({copy}){video.suffix}"
        record = DOWNLOAD_DIR / "_finished" / f"{vid}_{copy}.json"
    video.rename(target)
    details["file"] = target.name
    write_json(record, details)
    return details


def record(vid: str) -> dict:
    try:
        download(vid)
    except FileNotFoundError:
        return {"status": "failed", "error": "yt-dlp isn't installed"}
    stopped = datetime.now(timezone.utc)
    video = find_video(work_dir(vid))
    if video is None:
        return {"status": "failed", "error": why_nothing(vid)}
    seconds = read_length(video)
    if not seconds or not all(plays_at(video, seconds * part) for part in (0, 0.5, 0.95)):
        video.rename(video.with_name(f"{video.name}.{int(time.time())}.broken"))
        return {"status": "failed", "error": "the file doesn't play"}
    expected = expected_length(vid, stopped)
    result = {"status": "short" if is_short(seconds, expected) else "saved", "seconds": seconds, "expected": expected}
    return result | store(vid, video)


def main() -> None:
    vid = sys.argv[1]
    signal.signal(signal.SIGINT, lambda *_: None)
    try:
        result = record(vid)
    except Exception:
        with open(DOWNLOAD_DIR / "_logs" / f"{vid}.log", "a", encoding="utf-8") as logfile:
            traceback.print_exc(file=logfile)
        result = {"status": "failed", "error": "something broke while checking the file"}
    write_json(work_dir(vid) / "result.json", result)


if __name__ == "__main__":
    main()