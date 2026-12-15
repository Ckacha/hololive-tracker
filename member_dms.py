import logging
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

from config import DB_FILE
from holodex import channel_name, is_long_running, scheduled_start
from slack_bot import format_when, post_message

log = logging.getLogger("tracker")

KEEP_SENT_DAYS = 14


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(DB_FILE, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode = WAL")
    db.execute("""
        CREATE TABLE IF NOT EXISTS sent_dms (
            user_id  TEXT NOT NULL,
            video_id TEXT NOT NULL,
            kind     TEXT NOT NULL,
            sent_at  TEXT NOT NULL,
            PRIMARY KEY (user_id, video_id, kind)
        )
    """)
    return db


def timings_of(row: sqlite3.Row) -> dict:
    return {
        "announce": row["on_announce"] == 1,
        "live": row["on_live"] == 1,
        "minutes": [int(m) for m in (row["remind_minutes"] or "").split(",") if m],
    }


def load_follows(db: sqlite3.Connection) -> dict[str, list[tuple[str, dict]]]:
    try:
        rows = db.execute("""
            SELECT w.user_id, w.channel_id,
                   COALESCE(w.on_announce, u.on_announce) AS on_announce,
                   COALESCE(w.on_live, u.on_live) AS on_live,
                   CASE WHEN w.on_announce IS NULL THEN u.remind_minutes ELSE w.remind_minutes END AS remind_minutes
            FROM watches w JOIN users u ON u.user_id = w.user_id
        """).fetchall()
    except sqlite3.OperationalError:
        return {}
    follows: dict[str, list[tuple[str, dict]]] = {}
    for r in rows:
        follows.setdefault(r["channel_id"], []).append((r["user_id"], timings_of(r)))
    return follows


def channel_ids(video: dict) -> set[str]:
    ids = {video.get("channel", {}).get("id")}
    ids.update(m.get("id") for m in video.get("mentions") or [])
    ids.discard(None)
    return ids


def due_kinds(video: dict, timings: dict, now: datetime) -> list[str]:
    status = video.get("status")
    start = scheduled_start(video)
    kinds = []
    if timings["announce"]:
        kinds.append("announce")
    if timings["live"] and status == "live":
        kinds.append("live")
    if status == "upcoming" and start:
        kinds += [str(m) for m in timings["minutes"] if now >= start - timedelta(minutes=m)]
    return kinds


def build_dm(user_id: str, video: dict, member: str, kinds: list[str]) -> dict:
    url = f"https://www.youtube.com/watch?v={video['id']}"
    title = video.get("title") or url
    host = channel_name(video)
    who = member if member == host else f"{member} (on {host}'s stream)"
    if "live" in kinds:
        headline = f":red_circle: {who} is live now"
    elif kinds == ["announce"]:
        headline = f"{who} has a new stream on YouTube"
    else:
        headline = f"Reminder: {who} streams soon"
    text = f"{headline}\nWhen: {format_when(video)}\n<{url}|{title}>"
    return {
        "channel": user_id,
        "text": f"{headline}: {title}",
        "blocks": [{
            "type": "section",
            "text": {"type": "mrkdwn", "text": text},
            "accessory": {
                "type": "image",
                "image_url": f"https://i.ytimg.com/vi/{video['id']}/hqdefault.jpg",
                "alt_text": title,
            },
        }],
        "unfurl_links": False,
    }


def member_name(video: dict, cid: str) -> str:
    for channel in [video.get("channel", {}), *(video.get("mentions") or [])]:
        if channel.get("id") == cid:
            return channel_name({"channel": channel})
    return channel_name(video)


def notify_followers(streams: list[dict]) -> None:
    now = datetime.now(timezone.utc)
    with closing(connect()) as db:
        follows = load_follows(db)
        if not follows:
            return
        for video in streams:
            vid = video.get("id")
            if not vid or is_long_running(video):
                continue
            for cid in channel_ids(video) & follows.keys():
                for user_id, timings in follows[cid]:
                    sent = {r["kind"] for r in db.execute(
                        "SELECT kind FROM sent_dms WHERE user_id = ? AND video_id = ?", (user_id, vid))}
                    kinds = [k for k in due_kinds(video, timings, now) if k not in sent]
                    if not kinds:
                        continue
                    if not post_message(build_dm(user_id, video, member_name(video, cid), kinds)):
                        continue
                    db.executemany(
                        "INSERT OR IGNORE INTO sent_dms (user_id, video_id, kind, sent_at) VALUES (?, ?, ?, ?)",
                        [(user_id, vid, k, now.isoformat()) for k in kinds])
                    db.commit()
                    log.info("DM    %s %s %s", user_id, vid, ",".join(kinds))
        prune(db, now)


def prune(db: sqlite3.Connection, now: datetime) -> None:
    cutoff = (now - timedelta(days=KEEP_SENT_DAYS)).isoformat()
    db.execute("DELETE FROM sent_dms WHERE sent_at < ?", (cutoff,))
    db.execute("DELETE FROM sent_dms WHERE user_id NOT IN (SELECT user_id FROM users)")
    db.commit()
