import hashlib
import json
import logging
import sqlite3
import urllib.error
import urllib.request

from datetime import datetime, timedelta, timezone
from html import escape
from bot.config import EMAIL_FROM, RESEND_API_KEY, SITE_URL

log = logging.getLogger("tracker")

RESEND_URL = "https://api.resend.com/emails"
MAX_PER_DAY = 25 

_paused_until = datetime.min.replace(tzinfo=timezone.utc)

def status() -> str:
    return "on" if RESEND_API_KEY and EMAIL_FROM else "off (RESEND_API_KEY or EMAIL_FROM not set)"

def midnight(now: datetime) -> datetime:
    return now.replace(hour=0, minute=0, second=0, microsecond=0)

def sent_today(db: sqlite3.Connection, user_id: str, now: datetime) -> int:
    return db.execute(
        "SELECT COUNT(*) FROM (SELECT DISTINCT video_id, sent_at FROM sent_dms"
        " WHERE user_id = ? AND kind LIKE 'email:%' AND sent_at >= ?)",
        (user_id, midnight(now).isoformat()),
    ).fetchone()[0]

def build_email(address: str, alert: dict, last_today: bool) -> dict:
    title, when, url = alert["title"], alert["when"], alert["url"]
    footer = f"You get this because of your cards at {SITE_URL}. Turn off email there any time."
    if last_today:
        footer = f"That's {MAX_PER_DAY} emails today, so no more until tomorrow. {footer}"
    return {
        "from": EMAIL_FROM,
        "to": [address],
        "subject": f"{alert['headline']}: {title}",
        "text": "\n".join([alert["headline"], title, *([when] if when else []), url, "", footer]),
        "html": (
            '<div style="font-family:sans-serif;max-width:480px">'
            f'<h2 style="margin:0 0 12px">{escape(alert["headline"])}</h2>'
            f'<a href="{escape(url)}"><img src="{escape(alert["image"])}" alt="" width="480" style="max-width:100%;border-radius:8px"></a>'
            f'<p style="margin:12px 0"><a href="{escape(url)}">{escape(title)}</a></p>'
            + (f'<p style="margin:12px 0">{escape(when)}</p>' if when else "")
            + f'<p style="margin:24px 0 0;color:#777;font-size:12px">{escape(footer)}</p></div>'
        ),
    }

def send_email(db: sqlite3.Connection, user_id: str, alert: dict, key: str, now: datetime) -> bool:
    """True means it's dealt with. False means try again next poll."""
    global _paused_until
    account = db.execute("SELECT address FROM email_accounts WHERE user_id = ?", (user_id,)).fetchone()
    if account is None:
        return True
    if status() != "on":
        log.warning("Email skipped for %s: %s", user_id, status())
        return True
    if now < _paused_until:
        return False
    count = sent_today(db, user_id, now)
    if count >= MAX_PER_DAY:
        log.info("EMAIL skipped for %s: %d sent today", user_id, count)
        return True

    req = urllib.request.Request(
        RESEND_URL,
        data=json.dumps(build_email(account["address"], alert, last_today=count == MAX_PER_DAY - 1)).encode(),
        headers={
            "Authorization": f"Bearer {RESEND_API_KEY}",
            "Content-Type": "application/json",
            "User-Agent": "hololive-tracker",
            # i have learned what the word idempotency means, thanks resend
            # DONT EDIT THIS 
            "Idempotency-Key": hashlib.sha256(f"{user_id}:{key}".encode()).hexdigest(),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10):
            return True
    except urllib.error.HTTPError as e:
        try:
            error = json.loads(e.read()).get("name", "")
        except (ValueError, AttributeError):
            error = ""
        if error == "invalid_idempotent_request":  
            return True
        if error in ("daily_quota_exceeded", "monthly_quota_exceeded"):
            _paused_until = midnight(now) + timedelta(days=1)
            log.warning("Resend %s, no emails until %s", error, _paused_until)
            return False
        log.warning("Email failed: %s %s", e.code, error)
        return e.code in (400, 422) 
    except Exception as e:
        log.warning("Email failed: %s", e)
        return False
