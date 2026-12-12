import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from moodle_ai_agent.application.databases import timeline_database

MAX_UPCOMING = 25
MAX_OVERDUE = 15
WEEK_SECONDS = 7 * 86400
MAX_RECENT_DONE = 5
MAX_UPDATES = 10
TASK_TEXT_CHARS = 700
DONE_WINDOW_DAYS = 14
UPDATE_BODY_CHARS = 160

STUDENT_TIMEZONE = "Europe/Kyiv"


def _timezone():
    try:
        return ZoneInfo(STUDENT_TIMEZONE)
    except ZoneInfoNotFoundError:
        return timezone.utc


def _when(ts: int, zone) -> str:
    return datetime.fromtimestamp(ts, zone).strftime("%Y-%m-%d %H:%M")


def _relative(delta: int) -> str:
    hours = abs(delta) // 3600
    amount = f"{hours} h" if hours < 48 else f"{hours // 24} days"

    return f"overdue by {amount}" if delta < 0 else f"in {amount}"


def _item(row, now: int, zone) -> str:
    head = f"- {row['title']} ({row['course']}, {row['kind']}): due {_when(row['due_ts'], zone)}, {_relative(row['due_ts'] - now)}"
    task = (row["description"] or "").strip()

    return f"{head}\n  Task text: {task[:TASK_TEXT_CHARS]}" if task else f"{head}\n  Task text: none in Moodle"


class TimelineContext:
    """The student's Moodle deadlines and updates as prompt text, so the agent
    can answer what is due and what a task asks for."""

    def for_user(self, user_id: int, now: int | None = None) -> str | None:
        now = now or int(time.time())
        zone = _timezone()
        rows = timeline_database.list_deadlines(user_id, now - DONE_WINDOW_DAYS * 86400)
        visible = [row for row in rows if not row["dismissed"]]
        open_items = [row for row in visible if row["status"] == "open"]
        done_items = [row for row in visible if row["status"] == "done"][-MAX_RECENT_DONE:]
        updates = timeline_database.list_updates(user_id, MAX_UPDATES)

        if not open_items and not done_items and not updates:
            return None

        lines = [f"Deadlines. Now: {_when(now, zone)} (student's time zone)."]

        upcoming = [row for row in open_items if row["due_ts"] >= now]
        overdue = sorted((row for row in open_items if row["due_ts"] < now), key=lambda row: -row["due_ts"])
        groups = [
            ("Due within the next 7 days", [row for row in upcoming if row["due_ts"] < now + WEEK_SECONDS]),
            ("Due later", [row for row in upcoming if row["due_ts"] >= now + WEEK_SECONDS][:MAX_UPCOMING]),
            ("Overdue and not submitted, most recent first (old ones may no longer matter)", overdue[:MAX_OVERDUE]),
        ]

        for title, rows in groups:
            lines.append(f"{title}:" if rows else f"{title}: none.")

            for row in rows:
                lines.append(_item(row, now, zone))

        if done_items:
            lines.append("Recently submitted or finished:")
            lines += [f"- {row['title']} ({row['course']})" for row in done_items]

        if updates:
            lines.append("Recent Moodle updates, newest first:")

            for row in updates:
                body = f": {row['body'][:UPDATE_BODY_CHARS]}" if row["body"] else ""
                lines.append(f"- {_when(row['created_ts'], zone)} {row['title']}{body}")

        return "\n".join(lines)
