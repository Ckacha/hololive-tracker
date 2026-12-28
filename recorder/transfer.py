import json
import sys
import time

from bot.config import DOWNLOAD_DIR, OWNER_SLACK_ID
from bot.slack_bot import post_message
from recorder.job import STATE_FILE, read_json, write_json

FINISHED = DOWNLOAD_DIR / "_finished"
REQUEST = DOWNLOAD_DIR / "_transfer.json"  
SPEED = DOWNLOAD_DIR / "_speed.json"      
SEEN = DOWNLOAD_DIR / "_pc_seen"         
WAIT_SECONDS = 300
PC_GONE_SECONDS = 60


def finished_files() -> list[dict]:
    found = []
    for record in sorted(FINISHED.glob("*.json")):
        details = read_json(record)
        path = DOWNLOAD_DIR / details["file"]
        if path.is_file():
            found.append({"name": record.stem, "path": str(path), **details})
    return found


def size(count: int) -> str:
    return f"{count / 1e9:.1f} GB"


def files(count: int) -> str:
    return f"{count} file{'' if count == 1 else 's'}"


def duration(seconds: float) -> str:
    minutes = max(1, round(seconds / 60))
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes}m" if hours else f"{minutes} min"


def pc_is_connected() -> bool:
    return SEEN.exists() and time.time() - SEEN.stat().st_mtime < PC_GONE_SECONDS


def request() -> str:
    if REQUEST.exists() and read_json(REQUEST)["picked_up"]:
        return "A transfer is already going. I'll message you when it's done."
    waiting = finished_files()
    recordings = read_json(STATE_FILE)["recordings"] if STATE_FILE.exists() else {}
    busy = sum(1 for r in recordings.values() if r["status"] == "running")
    still = f" {busy} still recording, so not included." if busy else ""
    if not waiting:
        return f"Nothing to transfer right now.{still}"
    if not REQUEST.exists():
        write_json(REQUEST, {"picked_up": False, "moved": 0, "bytes": 0})
    total = sum(f["bytes"] for f in waiting)
    takes = f", about {duration(total / read_json(SPEED)['bytes_per_second'])}" if SPEED.exists() else ""
    reply = f":package: Transferring {files(len(waiting))}, {size(total)}{takes}.{still}"
    if not pc_is_connected():
        reply += "\nYour PC isn't connected, so it'll start once it's on and you're logged in."
    return reply


def wait() -> str:
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    until = time.monotonic() + WAIT_SECONDS
    while True:
        SEEN.touch()
        if REQUEST.exists():
            write_json(REQUEST, {**read_json(REQUEST), "picked_up": True})
            return json.dumps(finished_files())
        if time.monotonic() > until:
            return "null"
        time.sleep(2)


def delete(name: str, sha256: str) -> None:
    SEEN.touch()
    match = [f for f in finished_files() if f["name"] == name and f["sha256"] == sha256]
    if not match or not REQUEST.exists():
        sys.exit(f"Not deleting {name}: no such recording waiting")
    (DOWNLOAD_DIR / match[0]["file"]).unlink()
    (FINISHED / f"{name}.json").unlink()
    progress = read_json(REQUEST)
    write_json(REQUEST, {**progress, "moved": progress["moved"] + 1, "bytes": progress["bytes"] + match[0]["bytes"]})


def done(report: dict) -> None:
    if not REQUEST.exists():
        return
    progress = read_json(REQUEST)
    if report["bytes"] > 50e6 and report["seconds"] > 0: \
        write_json(SPEED, {"bytes_per_second": report["bytes"] / report["seconds"]})
    lines = []
    if progress["moved"]:
        lines.append(f":white_check_mark: {files(progress['moved'])} moved to your PC, {size(progress['bytes'])} freed on the server.")
    if report["failed"]:
        lines.append(f":x: {files(len(report['failed']))} couldn't be moved and stayed on the server:")
        lines += [f"• {line}" for line in report["failed"]]
    text = "\n".join(lines) or "Nothing was left to transfer."
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    if not post_message({"channel": OWNER_SLACK_ID, "text": text}):
        sys.exit("Slack didn't take the message")
    REQUEST.unlink()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    command, *args = sys.argv[1:] or [""]
    if command == "request":
        print(request())
    elif command == "wait":
        print(wait())
    elif command == "delete" and len(args) == 2:
        delete(*args)
    elif command == "done":
        done(json.load(sys.stdin))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
