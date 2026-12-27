import logging
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

from bot.cards import Card, match
from bot.config import DB_FILE, ROOT
from bot.holodex import channel_name, fetch_uploads, is_long_running, parse_time, scheduled_start, video_type
from bot.mail import send_email
from bot.push import send_push
from bot.slack_bot import format_when, post_message

log = logging.getLogger("tracker")

KEEP_SENT_DAYS = 14
SENT_PREFIX = {"slack": "", "push": "push:", "email": "email:"} 
UPLOAD_MAX_AGE = timedelta(hours=24)
MIGRATIONS = sorted((ROOT / "migrations").glob("*.sql"))

def migrate(db: sqlite3.Connection) -> None:
    def version() -> int:
        return db.execute("PRAGMA user_version").fetchone()[0]

    for path in MIGRATIONS:
        number = int(path.name.split("_")[0])
        if version() >= number:
            continue
        try:
            db.executescript(path.read_text(encoding="utf-8"))
        except sqlite3.OperationalError:
            db.rollback()
            if version() < number: 
                raise

def connect() -> sqlite3.Connection:
    db = sqlite3.connect(DB_FILE, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode = WAL")
    migrate(db)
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


def load_cards(db: sqlite3.Connection) -> list[Card]:
    return [Card.from_row(r) for r in db.execute("SELECT * FROM cards WHERE paused = 0 ORDER BY id")]


def due_kinds(video: dict, card: Card, now: datetime) -> set[str]:
    posted = parse_time(video["published_at"]) if video.get("published_at") else now
    is_new = posted >= card.updated_at
    if video_type(video) in ("video", "short"):
        return {"announce"} if is_new and posted >= now - UPLOAD_MAX_AGE else set()

    status = video.get("status")
    start = scheduled_start(video)
    kinds = set()
    if card.announce and is_new:
        kinds.add("announce")
    if card.live and status == "live":
        kinds.add("live")
    if status == "upcoming" and start:
        kinds |= {str(m) for m in card.minutes if now >= start - timedelta(minutes=m)}
    return kinds


def build_headline(video: dict, guests: list[str], kinds: set[str]) -> str:
    host = channel_name(video)
    kind = video_type(video)
    if kind in ("video", "short"):
        headline = f"{host} posted a new {kind}"
    elif "live" in kinds:
        headline = f"🔴 {host} is live now"
    elif kinds == {"announce"}:
        headline = f"{host} has a new {kind} on YouTube"
    else:
        headline = f"Reminder: {host} streams soon"
    if guests:
        headline += f" (mentions {', '.join(guests)})"
    return headline


def build_push(video: dict, guests: list[str], kinds: set[str]) -> dict:
    url = f"https://www.youtube.com/watch?v={video['id']}"
    body = video.get("title") or url
    if video.get("status") == "upcoming":
        body += f"\n{format_when(video)}"
    return {
        "title": build_headline(video, guests, kinds),
        "body": body,
        "url": url,
        "image": f"https://i.ytimg.com/vi/{video['id']}/hqdefault.jpg",
        "tag": video["id"],
    }


def build_alert_email(video: dict, guests: list[str], kinds: set[str]) -> dict:
    url = f"https://www.youtube.com/watch?v={video['id']}"
    when = format_when(video).split(" (")[0] if video.get("status") == "upcoming" else ""
    return {
        "headline": build_headline(video, guests, kinds),
        "title": video.get("title") or url,
        "when": when,
        "url": url,
        "image": f"https://i.ytimg.com/vi/{video['id']}/hqdefault.jpg",
    }


def build_dm(user_id: str, video: dict, guests: list[str], kinds: set[str], card_names: list[str]) -> dict:
    url = f"https://www.youtube.com/watch?v={video['id']}"
    title = video.get("title") or url
    is_upload = video_type(video) in ("video", "short")
    headline = build_headline(video, guests, kinds)
    lines = [headline, f"<{url}|{title}>"]
    if not is_upload:
        lines.insert(1, f"When: {format_when(video)}")
    if card_names:
        lines.append(f"_Card: {', '.join(card_names)}_")
    return {
        "channel": user_id,
        "text": f"{headline}: {title}",
        "blocks": [{
            "type": "section",
            "text": {"type": "mrkdwn", "text": "\n".join(lines)},
            "accessory": {
                "type": "image",
                "image_url": f"https://i.ytimg.com/vi/{video['id']}/hqdefault.jpg",
                "alt_text": title,
            },
        }],
        "unfurl_links": False,
    }


def with_uploads(streams: list[dict], cards: list[Card]) -> list[dict]:
    if not any(card.types & {"video", "short"} for card in cards):
        return streams
    try:
        return streams + fetch_uploads()
    except Exception as e:
        log.warning("Holodex uploads fetch failed: %s", e)
        return streams

def notify_followers(streams: list[dict]) -> None:
    now = datetime.now(timezone.utc)
    with closing(connect()) as db:
        by_user: dict[str, list[Card]] = {}
        for card in load_cards(db):
            by_user.setdefault(card.user_id, []).append(card)
        videos = with_uploads(streams, [c for cards in by_user.values() for c in cards])
        for video in videos:
            if not video.get("id") or is_long_running(video):
                continue
            for user_id, cards in by_user.items():
                notify_user(db, user_id, cards, video, now)
        prune(db, now)


def notify_user(db: sqlite3.Connection, user_id: str, cards: list[Card], video: dict, now: datetime) -> None:
    vid = video["id"]
    due = []
    for card in cards:
        guests = match(card, video)
        if guests is not None and (kinds := due_kinds(video, card, now)):
            due.append((card, guests, kinds))
    if not due:
        return
    sent = {r["kind"] for r in db.execute(
        "SELECT kind FROM sent_dms WHERE user_id = ? AND video_id = ?", (user_id, vid))}
    for channel, prefix in SENT_PREFIX.items():
        already = {k.removeprefix(prefix) for k in sent if k.startswith(prefix)}
        pending = [(card, guests, kinds - already) for card, guests, kinds in due
                   if channel in card.send_to and kinds - already]
        if pending:
            notify_via(channel, db, user_id, pending, video, now)


def notify_via(channel: str, db: sqlite3.Connection, user_id: str, due: list[tuple[Card, list[str], set[str]]],
               video: dict, now: datetime) -> None:
    vid = video["id"]
    kinds = set().union(*(k for _, _, k in due))
    guests = [] if any(not g for _, g, _ in due) else list(dict.fromkeys(n for _, g, _ in due for n in g))
    if channel == "push":
        ok = send_push(db, user_id, build_push(video, guests, kinds))
    elif channel == "email":
        ok = send_email(db, user_id, build_alert_email(video, guests, kinds), f"{vid}:{','.join(sorted(kinds))}", now)
    else:
        names = list(dict.fromkeys(card.name for card, _, _ in due if card.name))
        ok = post_message(build_dm(user_id, video, guests, kinds, names))
    if not ok:
        return
    db.executemany(
        "INSERT OR IGNORE INTO sent_dms (user_id, video_id, kind, sent_at) VALUES (?, ?, ?, ?)",
        [(user_id, vid, SENT_PREFIX[channel] + k, now.isoformat()) for k in kinds])
    db.commit()
    log.info("SENT  %s %s %s %s", channel, user_id, vid, ",".join(sorted(kinds)))


def prune(db: sqlite3.Connection, now: datetime) -> None:
    cutoff = (now - timedelta(days=KEEP_SENT_DAYS)).isoformat()
    db.execute("DELETE FROM sent_dms WHERE sent_at < ?", (cutoff,))
    db.execute("DELETE FROM sent_dms WHERE user_id NOT IN (SELECT user_id FROM users)")
    db.commit()
