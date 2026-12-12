import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

REQUEST_TIMEOUT_SECONDS = 30
MAX_PAGE_SIZE = 50

# Some Moodle sites answer 403 to the default Python User-Agent.
USER_AGENT = "MoodleMobile/4.1 (Linux; Android 13)"


class MoodleApiError(RuntimeError):
    pass


class MoodleApi:
    """Read-only calls to the Moodle web-service API with the token that
    moodle-dl saved in the user's workspace."""

    def __init__(self, data_dir: Path):
        config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))

        if not config.get("token"):
            raise MoodleApiError("No Moodle token yet")

        scheme = "http" if config.get("use_http") else "https"
        path = config.get("moodle_path", "/").rstrip("/")
        self._endpoint = f"{scheme}://{config['moodle_domain']}{path}/webservice/rest/server.php"
        self._token = config["token"]
        self._user_id: int | None = None

    def call(self, function: str, **params):
        query = urllib.parse.urlencode(
            {
                "wstoken": self._token,
                "wsfunction": function,
                "moodlewsrestformat": "json",
                **params,
            }
        )
        request = urllib.request.Request(
            f"{self._endpoint}?{query}", headers={"User-Agent": USER_AGENT}
        )

        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                data = json.loads(response.read())
        except Exception as error:
            # Never include the URL: it carries the token.
            raise MoodleApiError(f"{function} failed: {type(error).__name__}") from None

        if isinstance(data, dict) and ("exception" in data or "errorcode" in data):
            raise MoodleApiError(f"{function}: {data.get('errorcode') or data.get('exception')}")

        return data

    @property
    def user_id(self) -> int:
        if self._user_id is None:
            self._user_id = int(self.call("core_webservice_get_site_info")["userid"])

        return self._user_id

    def action_events(self, since_days: int = 90, limit: int = 200) -> list[dict]:
        """Deadlines the student still has to act on: Moodle leaves out
        assignments that are already submitted and quizzes that are finished.
        Moodle returns at most 50 per request, so this pages up to `limit`."""
        since = int(time.time()) - since_days * 86400
        events: list[dict] = []
        after_id = 0

        while len(events) < limit:
            page = self.call(
                "core_calendar_get_action_events_by_timesort",
                timesortfrom=since,
                limitnum=min(MAX_PAGE_SIZE, limit - len(events)),
                aftereventid=after_id,
            ).get("events", [])
            events += page

            if len(page) < MAX_PAGE_SIZE:
                break

            after_id = page[-1]["id"]

        return events

    def notifications(self, limit: int = 30) -> list[dict]:
        data = self.call(
            "message_popup_get_popup_notifications", useridto=self.user_id, limit=limit
        )

        return data.get("notifications", [])
