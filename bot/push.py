import json
import logging
import sqlite3

from urllib.parse import urlsplit
from bot.config import SITE_URL, VAPID_PRIVATE_KEY

try:
    from pywebpush import WebPushException, webpush
except ImportError:
    webpush = None
    # make sure to add a future noti in case this fails for some reason

log = logging.getLogger("tracker")
TTL_SECONDS = 3600
GONE = (404, 410)

def status() -> str:
    if not VAPID_PRIVATE_KEY or not SITE_URL:
        return "off (VAPID_PRIVATE_KEY or SITE_URL not set)"
    if webpush is None:
        return "off (pywebpush isn't installed! Run pip install -r requirements.txt)"
    return "on"


def send_push(db: sqlite3.Connection, user_id: str, payload: dict) -> bool:
    devices = db.execute("SELECT * FROM push_devices WHERE user_id = ?", (user_id,)).fetchall()
    if not devices:
        return True
    if status() != "on":
        log.warning("Push skipped for %s: %s", user_id, status())
        return True
    results = [_send_to_device(db, device, payload) for device in devices]
    return any(results)

def _send_to_device(db: sqlite3.Connection, device: sqlite3.Row, payload: dict) -> bool:
    try:
        webpush(
            subscription_info={
                "endpoint": device["endpoint"],
                "keys": {"p256dh": device["p256dh"], "auth": device["auth"]},
            },
            data=json.dumps(payload),
            vapid_private_key=VAPID_PRIVATE_KEY,
            vapid_claims={"sub": f"https://{urlsplit(SITE_URL).hostname}"},
            ttl=TTL_SECONDS,
            headers={"Urgency": "high"},  # MAKE SURE TO TEST HOW MUCH BATTERY DRAIN THIS CAUSES
            timeout=10,
        )
    except WebPushException as e:
        if e.response is not None and e.response.status_code in GONE:
            db.execute("DELETE FROM push_devices WHERE endpoint = ?", (device["endpoint"],))
            db.commit()
            log.info("PUSH  removed an expired device for %s", device["user_id"])
            return True
        log.warning("Push failed: %s", e)
        return False
    except Exception as e: 
        log.warning("Push failed: %s", e)
        return False
    return True
