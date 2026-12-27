import json
import logging
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request

from contextlib import closing
from datetime import datetime, timedelta, timezone
from bot.cards import Card, match
from bot.config import GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, SITE_URL
from bot.holodex import channel_name, fetch_videos, is_long_running, parse_time, scheduled_start
from bot.member_dms import connect, load_cards
from bot.slack_bot import post_message

log = logging.getLogger("tracker")

TOKEN_URL = "https://oauth2.googleapis.com/token"
CALENDARS_URL = "https://www.googleapis.com/calendar/v3/calendars"
EVENT_LENGTH = timedelta(hours=1) 
MAX_REMINDERS = 5  
MAX_CHANGES = 30 
KEEP_DAYS = 14
MAX_LOOKUPS = 50  # holodex limit? weird 55 worked but uh we gon be safe
LOOKUP_DAYS = 2  

_access_tokens: dict[str, tuple[str, str, float]] = {}

class Disconnected(Exception):
    pass
class CalendarGone(Exception):
    pass

def status() -> str:
    return "on" if GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET else "off (GOOGLE_CLIENT_ID or GOOGLE_CLIENT_SECRET not set)"


def access_token(account: sqlite3.Row) -> str:
    user_id, refresh_token = account["user_id"], account["refresh_token"]
    saved_for, token, expires = _access_tokens.get(user_id, ("", "", 0.0))
    if saved_for == refresh_token and time.time() < expires:
        return token
    body = urllib.parse.urlencode({
        "client_id": GOOGLE_CLIENT_ID,
        "client_secret": GOOGLE_CLIENT_SECRET,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(TOKEN_URL, data=body), timeout=10) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        if b"invalid_grant" in e.read():
            raise Disconnected from e
        raise
    _access_tokens[user_id] = (refresh_token, data["access_token"], time.time() + data["expires_in"] - 60)
    return data["access_token"]

def call(account: sqlite3.Row, method: str, event_id: str = "", event: dict | None = None) -> int:
    url = f"{CALENDARS_URL}/{urllib.parse.quote(account['calendar_id'], safe='')}/events"
    if event_id:
        url += f"/{event_id}"
    req = urllib.request.Request(
        url,
        method=method,
        data=json.dumps(event).encode() if event is not None else None,
        headers={"Authorization": f"Bearer {access_token(account)}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        if e.code in (404, 409, 410):
            return e.code
        if e.code == 401:
            _access_tokens.pop(account["user_id"], None)
        raise

def event_id(video_id: str) -> str:
    return "holo" + video_id.encode().hex()

def build_event(video: dict, start: datetime, reminders: set[int]) -> dict:
    url = f"https://www.youtube.com/watch?v={video['id']}"
    return {
        "summary": f"{channel_name(video)}: {video.get('title') or url}",
        "description": url,
        "location": url,
        "start": {"dateTime": start.isoformat()},
        "end": {"dateTime": (start + EVENT_LENGTH).isoformat()},
        "transparency": "transparent", 
        "reminders": {
            "useDefault": False,
            "overrides": [{"method": "popup", "minutes": m} for m in sorted(reminders)[:MAX_REMINDERS]],
        },
    }

def wanted_events(streams: list[dict], cards: list[Card]) -> dict[str, tuple[datetime, dict]]:
    wanted = {}
    for video in streams:
        start = scheduled_start(video)
        if not video.get("id") or start is None or is_long_running(video):
            continue
        matching = [c for c in cards if "calendar" in c.send_to and match(c, video) is not None]
        if matching:
            reminders = {m for c in matching for m in c.minutes} | ({0} if any(c.live for c in matching) else set())
            wanted[video["id"]] = (start, build_event(video, start, reminders))
    return wanted

def add(account: sqlite3.Row, video_id: str, event: dict) -> None:
    code = call(account, "POST", event={"id": event_id(video_id), **event})
    if code == 409:
        code = call(account, "PUT", event_id(video_id), {"status": "confirmed", **event})
    if code in (404, 410):
        raise CalendarGone

def sync_user(db: sqlite3.Connection, account: sqlite3.Row, wanted: dict, now: datetime) -> None:
    user_id = account["user_id"]
    saved = {r["video_id"]: r for r in db.execute("SELECT * FROM calendar_events WHERE user_id = ?", (user_id,))}
    changes = 0
    for video_id, (start, event) in wanted.items():
        text = json.dumps(event, ensure_ascii=False)
        old = saved.get(video_id)
        if changes >= MAX_CHANGES:
            return
        if old is None and start > now:
            add(account, video_id, event)
            action = "added"
        elif old is not None and old["event"] != text and max(start, parse_time(old["starts_at"])) > now:
            call(account, "PATCH", event_id(video_id), event)
            action = "updated"
        else:
            continue
        changes += 1
        db.execute("INSERT OR REPLACE INTO calendar_events (user_id, video_id, starts_at, event) VALUES (?, ?, ?, ?)",
                   (user_id, video_id, start.isoformat(), text))
        db.commit()
        log.info("GCAL  %s %s %s", action, user_id, video_id)

    for video_id, row in saved.items():
        if video_id in wanted or parse_time(row["starts_at"]) <= now:
            continue
        if changes >= MAX_CHANGES:
            return
        call(account, "DELETE", event_id(video_id))
        changes += 1
        db.execute("DELETE FROM calendar_events WHERE user_id = ? AND video_id = ?", (user_id, video_id))
        db.commit()
        log.info("GCAL  removed %s %s", user_id, video_id)

def find_ended(db: sqlite3.Connection, streams: list[dict], now: datetime) -> dict[str, tuple[datetime, datetime]]:
    listed = {v.get("id") for v in streams}  
    rows = db.execute(
        "SELECT DISTINCT video_id FROM calendar_events WHERE ended = 0 AND starts_at > ? ORDER BY starts_at",
        ((now - timedelta(days=LOOKUP_DAYS)).isoformat(),),
    )
    waiting = [r["video_id"] for r in rows if r["video_id"] not in listed][:MAX_LOOKUPS]
    ended = {}
    for video in fetch_videos(waiting) if waiting else []:
        if video.get("start_actual") and video.get("end_actual"):
            start, end = parse_time(video["start_actual"]), parse_time(video["end_actual"])
            if end > start:
                ended[video["id"]] = (start, end)
    return ended

def set_real_times(db: sqlite3.Connection, account: sqlite3.Row, ended: dict[str, tuple[datetime, datetime]]) -> None:
    user_id = account["user_id"]
    for row in db.execute("SELECT video_id FROM calendar_events WHERE user_id = ? AND ended = 0", (user_id,)).fetchall():
        video_id = row["video_id"]
        if video_id not in ended:
            continue
        start, end = ended[video_id]
        call(account, "PATCH", event_id(video_id),
             {"start": {"dateTime": start.isoformat()}, "end": {"dateTime": end.isoformat()}})
        db.execute("UPDATE calendar_events SET ended = 1, starts_at = ? WHERE user_id = ? AND video_id = ?",
                   (start.isoformat(), user_id, video_id))
        db.commit()
        log.info("GCAL  set real times %s %s", user_id, video_id)

def disconnect(db: sqlite3.Connection, account: sqlite3.Row, calendar_gone: bool) -> None:
    user_id = account["user_id"]
    same = (user_id, account["refresh_token"])  
    if calendar_gone:
        if db.execute("DELETE FROM calendar_accounts WHERE user_id = ? AND refresh_token = ?", same).rowcount:
            db.execute("DELETE FROM calendar_events WHERE user_id = ?", (user_id,))
        reason = "the Hololive calendar was deleted"
    else:
        db.execute("UPDATE calendar_accounts SET refresh_token = '' WHERE user_id = ? AND refresh_token = ?", same)
        reason = "Google says I don't have access anymore"
    db.commit()
    log.info("GCAL  disconnected %s: %s", user_id, reason)
    post_message({
        "channel": user_id,
        "text": f"I stopped adding streams to your Google Calendar because {reason}. You can reconnect it at {SITE_URL}",
        "unfurl_links": False,
    })

def sync_calendars(streams: list[dict]) -> None:
    if status() != "on" or not streams:
        return
    now = datetime.now(timezone.utc)
    with closing(connect()) as db:
        cards = load_cards(db)
        try:
            ended = find_ended(db, streams, now)
        except Exception as e:
            log.warning("Couldn't look up finished streams, trying again next poll: %s", e)
            ended = {}
        for account in db.execute("SELECT * FROM calendar_accounts WHERE refresh_token != ''").fetchall():
            mine = [c for c in cards if c.user_id == account["user_id"]]
            try:
                set_real_times(db, account, ended)
                sync_user(db, account, wanted_events(streams, mine), now)
            except (Disconnected, CalendarGone) as e:
                disconnect(db, account, isinstance(e, CalendarGone))
            except Exception as e:
                log.warning("Google Calendar failed for %s, trying again next poll: %s", account["user_id"], e)
        db.execute("DELETE FROM calendar_events WHERE starts_at < ?", ((now - timedelta(days=KEEP_DAYS)).isoformat(),))
        db.commit()