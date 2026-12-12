import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from moodle_ai_agent.api.app import create_app
from moodle_ai_agent.application.databases import timeline_database, user_database
from moodle_ai_agent.moodle import timeline_sync

NOW = int(time.time())


def event(event_id, title, due, module="assign"):
    return {
        "id": event_id,
        "name": f"{title} is due",
        "activityname": title,
        "modulename": module,
        "timesort": due,
        "course": {"fullname": "Law &amp; Society", "shortname": "LAW"},
        "action": {"url": f"https://moodle.example.com/mod/{event_id}"},
    }


class FakeApi:
    events: list = []
    notifications: list = []

    def __init__(self, data_dir):
        pass

    def action_events(self, since_days, limit):
        return list(self.events)

    def notifications(self, limit=30):
        return list(self.inbox)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(user_database, "DB_PATH", tmp_path / "users.db")
    user_database.init_db()
    timeline_database.init_db()
    monkeypatch.setattr(timeline_sync, "MoodleApi", FakeApi)
    FakeApi.events, FakeApi.inbox = [], []

    user_id = user_database.add_user("a@b.co", "pw-123456", "login", "secret", "https://m.example.com")

    return SimpleNamespace(user_id=user_id, tmp=tmp_path)


def run_sync(env):
    timeline_sync.sync_timeline(env.user_id, env.tmp)


def titles(env):
    return [row["title"] for row in timeline_database.list_updates(env.user_id)]


def test_first_sync_stores_deadlines_without_announcing_them(env):
    FakeApi.events = [event(1, "Essay &#34;A&#34;", NOW + 86400)]

    run_sync(env)

    [row] = timeline_database.list_deadlines(env.user_id, 0)
    assert row["title"] == 'Essay "A"'
    assert row["course"] == "Law & Society"
    assert titles(env) == []
    assert timeline_database.synced_at(env.user_id) is not None


def test_later_syncs_report_new_moved_and_submitted_deadlines(env):
    FakeApi.events = [event(1, "Essay", NOW + 86400), event(2, "Quiz", NOW + 2 * 86400, "quiz")]
    run_sync(env)

    FakeApi.events = [event(1, "Essay", NOW + 3 * 86400), event(3, "Report", NOW + 5 * 86400)]
    run_sync(env)

    assert sorted(titles(env)) == ["Deadline moved: Essay", "New deadline: Report"]

    by_title = {r["title"]: r for r in timeline_database.list_deadlines(env.user_id, 0)}
    assert by_title["Quiz"]["status"] == "done"
    assert by_title["Essay"]["status"] == "open"

    run_sync(env)
    assert len(titles(env)) == 2


def test_truncated_page_never_marks_deadlines_done(env, monkeypatch):
    monkeypatch.setattr(timeline_sync, "EVENT_LIMIT", 1)
    FakeApi.events = [event(1, "Essay", NOW + 86400)]
    run_sync(env)

    FakeApi.events = [event(2, "Report", NOW + 86400)]
    run_sync(env)

    assert {r["status"] for r in timeline_database.list_deadlines(env.user_id, 0)} == {"open"}


def test_notifications_skip_unfilled_templates_and_keep_read_state(env):
    FakeApi.inbox = [
        {"id": "1", "subject": "Due: {$a->due date}", "timecreated": "5", "read": "False"},
        {"id": "2", "subject": "Grade posted", "fullmessage": "<p>You got 90</p>",
         "timecreated": "6", "read": "True", "contexturl": "https://x/y"},
        {"id": "3", "subject": "New file", "timecreated": "7", "read": "False"},
    ]

    run_sync(env)
    run_sync(env)

    assert titles(env) == ["New file", "Grade posted"]
    assert timeline_database.unread_updates(env.user_id) == 1
    assert timeline_database.list_updates(env.user_id)[1]["body"] == "You got 90"


def test_sync_survives_moodle_failures(env, monkeypatch):
    def broken(data_dir):
        raise RuntimeError("no token")

    monkeypatch.setattr(timeline_sync, "MoodleApi", broken)

    run_sync(env)

    assert timeline_database.synced_at(env.user_id) is None


def test_timeline_api_is_per_user_and_dismissable(env):
    FakeApi.events = [event(1, "Essay", NOW + 86400)]
    FakeApi.inbox = [{"id": "9", "subject": "Hello", "timecreated": "5", "read": "False"}]
    run_sync(env)
    token = user_database.create_session(env.user_id)
    other = user_database.add_user("c@d.co", "pw-123456", "l2", "s2", "https://m.example.com")
    other_token = user_database.create_session(other)

    with TestClient(create_app(SimpleNamespace())) as client:
        headers = {"Authorization": f"Bearer {token}"}
        body = client.get("/me/timeline", headers=headers).json()
        [item] = body["items"]
        assert item["title"] == "Essay" and not item["done"] and not item["dismissed"]
        assert body["synced_at"] is not None

        theirs = {"Authorization": f"Bearer {other_token}"}
        assert client.get("/me/timeline", headers=theirs).json()["items"] == []
        assert client.patch(f"/me/timeline/{item['id']}", json={"dismissed": True}, headers=theirs).status_code == 404

        assert client.patch(f"/me/timeline/{item['id']}", json={"dismissed": True}, headers=headers).status_code == 204
        assert client.get("/me/timeline", headers=headers).json()["items"][0]["dismissed"] is True

        assert client.get("/me/updates", headers=headers).json()["unread"] == 1
        assert client.post("/me/updates/read", headers=headers).status_code == 204
        assert client.get("/me/updates", headers=headers).json()["unread"] == 0
        assert client.get("/me/timeline").status_code == 401


def test_task_text_is_stored_and_refreshed(env):
    first = event(1, "КАЗУСИ", NOW + 86400)
    first["description"] = "<p>Choose your <b>variant</b> &amp; upload</p>"
    FakeApi.events = [first]
    run_sync(env)

    [row] = timeline_database.list_deadlines(env.user_id, 0)
    assert row["description"] == "Choose your variant & upload"

    first["description"] = "New text"
    run_sync(env)
    assert timeline_database.list_deadlines(env.user_id, 0)[0]["description"] == "New text"


def test_agent_context_lists_tasks_updates_and_missing_task_text(env):
    from moodle_ai_agent.agent.timeline_context import TimelineContext

    assert TimelineContext().for_user(env.user_id) is None

    with_text = event(1, "КАЗУСИ", NOW + 86400)
    with_text["description"] = "Solve the cases"
    FakeApi.events = [with_text, event(2, "Vocabularies", NOW - 3600), event(3, "Old essay", NOW + 2 * 86400)]
    FakeApi.inbox = [{"id": "7", "subject": "Grade posted", "timecreated": str(NOW), "read": "False"}]
    run_sync(env)
    FakeApi.events = [with_text, event(2, "Vocabularies", NOW - 3600)]
    run_sync(env)

    text = TimelineContext().for_user(env.user_id)

    assert "КАЗУСИ (Law & Society, assign)" in text and "Task text: Solve the cases" in text
    assert "Vocabularies" in text and "overdue by" in text and "Task text: none in Moodle" in text
    assert "Recently submitted or finished:\n- Old essay" in text
    assert "Grade posted" in text
