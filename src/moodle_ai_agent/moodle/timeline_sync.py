import html
import re
import time
from pathlib import Path

from moodle_ai_agent.application.databases import timeline_database as db
from moodle_ai_agent.logger import logger
from moodle_ai_agent.moodle.moodle_api import MoodleApi

WINDOW_DAYS = 90
EVENT_LIMIT = 200
NOTIFICATION_BODY_CHARS = 280
DESCRIPTION_CHARS = 1500

# Moodle sometimes sends notifications whose template was never filled in.
_UNFILLED = re.compile(r"\{\$")


def _clean(text: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def _deadline(event: dict) -> dict | None:
    due_ts = event.get("timesort") or event.get("timestart")

    if not due_ts:
        return None

    course = event.get("course") or {}

    return {
        "key": str(event["id"]),
        "title": _clean(event.get("activityname") or event.get("name") or "Untitled"),
        "course": _clean(course.get("fullname") or course.get("shortname") or ""),
        "kind": event.get("modulename") or "other",
        "due_ts": int(due_ts),
        "url": (event.get("action") or {}).get("url") or event.get("url"),
        # For assignments Moodle puts the teacher's task text here.
        "description": _clean(event.get("description"))[:DESCRIPTION_CHARS],
    }


def _sync_deadlines(user_id: int, api: MoodleApi, first_sync: bool) -> None:
    events = api.action_events(WINDOW_DAYS, EVENT_LIMIT)
    seen: set[str] = set()

    for event in events:
        item = _deadline(event)

        if item is None:
            continue

        seen.add(item["key"])
        change = db.upsert_deadline(user_id, item)

        if first_sync or change not in ("new", "moved"):
            continue

        verb = "New deadline" if change == "new" else "Deadline moved"
        db.add_update(
            user_id,
            key=f"deadline:{item['key']}:{item['due_ts']}",
            kind="deadline",
            title=f"{verb}: {item['title']}",
            body=item["course"],
            url=item["url"],
        )

    # A full page means Moodle may have cut the list, so absence proves nothing.
    if len(events) < EVENT_LIMIT:
        db.mark_missing_done(user_id, seen, not_before=int(time.time()) - WINDOW_DAYS * 86400)


def _sync_notifications(user_id: int, api: MoodleApi) -> None:
    for notification in api.notifications():
        subject = _clean(notification.get("subject", ""))

        if not subject or _UNFILLED.search(subject):
            continue

        db.add_update(
            user_id,
            key=f"moodle:{notification['id']}",
            kind="notification",
            title=subject,
            body=_clean(notification.get("fullmessage", ""))[:NOTIFICATION_BODY_CHARS],
            url=notification.get("contexturl"),
            created_ts=int(notification.get("timecreated") or time.time()),
            read=str(notification.get("read")).lower() == "true",
        )


def sync_timeline(user_id: int, data_dir: Path) -> None:
    """Refresh deadlines and Moodle notifications. Never raises: the files are
    what matters, and the timeline catches up at the next sync."""
    try:
        api = MoodleApi(data_dir)
        first_sync = db.synced_at(user_id) is None
        parts = (
            ("deadlines", lambda: _sync_deadlines(user_id, api, first_sync)),
            ("notifications", lambda: _sync_notifications(user_id, api)),
        )
        failed = False

        for name, run in parts:
            try:
                run()
            except Exception as error:
                failed = True
                logger.warning("Timeline sync (%s) failed for user %s: %s", name, user_id, error)

        if not failed:
            db.mark_synced(user_id)
    except Exception as error:
        logger.warning("Timeline sync skipped for user %s: %s", user_id, error)
