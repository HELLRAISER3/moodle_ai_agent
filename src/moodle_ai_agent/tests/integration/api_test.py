import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from moodle_ai_agent.agent.retriever import RetrievedChunk, Source
from moodle_ai_agent.api.app import create_app
from moodle_ai_agent.application.application import Application
from moodle_ai_agent.application.conversation_service import ConversationService
from moodle_ai_agent.application.databases import user_database

CHUNK = RetrievedChunk(
    text="Pass mark is 60 points.",
    source=Source(label="Law/Grading.html", location="Grading", score=0.7),
)


class FakeAgent:
    def __init__(self):
        self.fail = False

    async def ainvoke(self, state):
        if self.fail:
            raise RuntimeError("model is down")

        return {"messages": [AIMessage(content="You need 60 points [1].")], "retrieved": [CHUNK]}


class FakeOnboarding:
    def __init__(self):
        self.ran = []

    def register(self, payload):
        return user_database.add_user(
            payload.email, payload.app_password, payload.moodle_login,
            payload.moodle_pass, payload.moodle_url,
        )

    def run(self, user_id, payload):
        self.ran.append((user_id, payload.moodle_login))
        user_database.mark_user_active(user_id)


class FakeScheduler:
    def __init__(self):
        self.scheduled = set()

    def run_now(self, user_id):
        return user_id in self.scheduled


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(user_database, "DB_PATH", tmp_path / "users.db")
    user_database.init_db()

    agent = FakeAgent()
    application = SimpleNamespace(
        onboarding_service=FakeOnboarding(),
        conversation_service=ConversationService(agent),
        moodle_scheduler=FakeScheduler(),
        indexing_progress=lambda user_id: {
            "total": 10, "completed": 4, "failed": 1, "remaining": 5,
        },
    )

    with TestClient(create_app(application)) as client:
        yield SimpleNamespace(client=client, agent=agent, app=application)


REGISTRATION = {
    "email": "Student@Example.com",
    "app_password": "correct horse",
    "moodle_url": "https://moodle.example.com",
    "moodle_login": "student",
    "moodle_pass": "moodle-secret",
}


def sign_up_and_log_in(client, **overrides):
    body = {**REGISTRATION, **overrides}
    user_id = client.post("/auth/register", json=body).json()["user_id"]
    token = client.post(
        "/auth/login", json={"email": body["email"], "app_password": body["app_password"]}
    ).json()["token"]

    return user_id, {"Authorization": f"Bearer {token}"}


def test_register_returns_at_once_and_connects_moodle_in_the_background(env):
    response = env.client.post("/auth/register", json=REGISTRATION)

    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    assert env.app.onboarding_service.ran == [(response.json()["user_id"], "student")]


def test_registration_needs_the_invite_code_when_one_is_configured(env, monkeypatch):
    from moodle_ai_agent.api.routes import auth

    monkeypatch.setattr(auth, "INVITE_CODE", "let-me-in")

    missing = env.client.post("/auth/register", json=REGISTRATION)
    wrong = env.client.post("/auth/register", json={**REGISTRATION, "invite_code": "guess"})
    right = env.client.post("/auth/register", json={**REGISTRATION, "invite_code": "let-me-in"})

    assert (missing.status_code, wrong.status_code, right.status_code) == (403, 403, 202)
    assert len(env.app.onboarding_service.ran) == 1


def test_register_rejects_duplicates_weak_passwords_and_bad_urls(env):
    env.client.post("/auth/register", json=REGISTRATION)

    duplicate = env.client.post("/auth/register", json={**REGISTRATION, "email": "student@example.com"})
    short = env.client.post("/auth/register", json={**REGISTRATION, "email": "a@b.co", "app_password": "short"})
    url = env.client.post("/auth/register", json={**REGISTRATION, "email": "c@d.co", "moodle_url": "ftp://x"})

    assert duplicate.status_code == 409
    assert short.status_code == 422
    assert url.status_code == 422


def test_login_and_token_protection(env):
    _, headers = sign_up_and_log_in(env.client)

    me = env.client.get("/me", headers=headers).json()
    assert me["email"] == "student@example.com"
    assert me["status"] == "active"
    assert me["indexing"] == {"total": 10, "completed": 4, "failed": 1, "remaining": 5}

    wrong = env.client.post("/auth/login", json={"email": REGISTRATION["email"], "app_password": "nope nope"})
    unknown = env.client.post("/auth/login", json={"email": "who@example.com", "app_password": "whatever1"})
    assert wrong.status_code == unknown.status_code == 401

    assert env.client.get("/me").status_code == 401
    assert env.client.get("/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_expired_token_is_rejected(env):
    user_id, _ = sign_up_and_log_in(env.client)
    expired = user_database.create_session(user_id, ttl_seconds=-1)

    response = env.client.get("/me", headers={"Authorization": f"Bearer {expired}"})

    assert response.status_code == 401


def test_chat_answers_with_sources_and_keeps_history(env):
    _, headers = sign_up_and_log_in(env.client)
    conversation_id = env.client.post("/conversations", headers=headers).json()["conversation_id"]

    reply = env.client.post(
        f"/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "How many points do I need?"},
    )

    assert reply.status_code == 200
    assert reply.json() == {
        "content": "You need 60 points [1].",
        "sources": [{"label": "Law/Grading.html", "location": "Grading", "score": 0.7}],
    }

    history = env.client.get(f"/conversations/{conversation_id}/messages", headers=headers).json()
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[0]["content"] == "How many points do I need?"
    assert history[1]["sources"][0]["label"] == "Law/Grading.html"


def test_conversations_are_private_to_their_owner(env):
    _, alice = sign_up_and_log_in(env.client)
    _, bob = sign_up_and_log_in(env.client, email="bob@example.com")
    conversation_id = env.client.post("/conversations", headers=alice).json()["conversation_id"]

    send = env.client.post(f"/conversations/{conversation_id}/messages", headers=bob, json={"content": "hi"})
    read = env.client.get(f"/conversations/{conversation_id}/messages", headers=bob)

    assert send.status_code == read.status_code == 404


def test_failed_model_call_gives_502_and_stores_nothing(env):
    _, headers = sign_up_and_log_in(env.client)
    conversation_id = env.client.post("/conversations", headers=headers).json()["conversation_id"]
    env.agent.fail = True

    failed = env.client.post(f"/conversations/{conversation_id}/messages", headers=headers, json={"content": "hello"})
    history = env.client.get(f"/conversations/{conversation_id}/messages", headers=headers).json()

    assert failed.status_code == 502
    assert history == []


def test_conversations_can_be_listed_renamed_and_deleted(env):
    _, headers = sign_up_and_log_in(env.client)
    first = env.client.post("/conversations", headers=headers).json()["conversation_id"]
    second = env.client.post("/conversations", headers=headers).json()["conversation_id"]

    # The first question names a conversation and makes it the most recent one.
    # (Activity is stored with one-second resolution, hence the pause.)
    time.sleep(1.1)
    env.client.post(f"/conversations/{first}/messages", headers=headers, json={"content": "How many points do I need to pass?"})
    listed = env.client.get("/conversations", headers=headers).json()
    assert [c["id"] for c in listed] == [first, second]
    assert listed[0]["title"] == "How many points do I need to pass?"
    assert listed[1]["title"] == "New conversation"

    renamed = env.client.patch(f"/conversations/{second}", headers=headers, json={"title": "  Exam   prep "})
    assert renamed.json()["title"] == "Exam prep"
    assert env.client.patch(f"/conversations/{second}", headers=headers, json={"title": ""}).status_code == 422

    assert env.client.delete(f"/conversations/{first}", headers=headers).status_code == 204
    assert [c["id"] for c in env.client.get("/conversations", headers=headers).json()] == [second]
    assert env.client.get(f"/conversations/{first}/messages", headers=headers).status_code == 404
    assert env.client.delete(f"/conversations/{first}", headers=headers).status_code == 404


def test_other_users_cannot_rename_or_delete_a_conversation(env):
    _, alice = sign_up_and_log_in(env.client)
    _, bob = sign_up_and_log_in(env.client, email="bob@example.com")
    conversation_id = env.client.post("/conversations", headers=alice).json()["conversation_id"]

    assert env.client.patch(f"/conversations/{conversation_id}", headers=bob, json={"title": "mine"}).status_code == 404
    assert env.client.delete(f"/conversations/{conversation_id}", headers=bob).status_code == 404
    assert env.client.get("/conversations", headers=bob).json() == []
    assert len(env.client.get("/conversations", headers=alice).json()) == 1


def test_auth_config_tells_the_form_whether_an_invite_code_is_needed(env, monkeypatch):
    from moodle_ai_agent.api.routes import auth

    assert env.client.get("/auth/config").json() == {"invite_required": False}
    monkeypatch.setattr(auth, "INVITE_CODE", "secret")
    assert env.client.get("/auth/config").json() == {"invite_required": True}


def test_moodle_details_can_be_changed_unless_a_connection_is_in_progress(env):
    user_id, headers = sign_up_and_log_in(env.client)
    fix = {"moodle_url": "https://moodle.example.org", "moodle_login": "new", "moodle_pass": "new-pass"}

    # /me exposes the saved (non-secret) details so the settings form can be pre-filled.
    me = env.client.get("/me", headers=headers).json()
    assert (me["moodle_url"], me["moodle_login"]) == ("https://moodle.example.com", "student")
    assert "moodle_pass" not in me

    for busy_status in (user_database.mark_user_syncing, user_database.mark_user_authenticating, user_database.mark_user_pending):
        busy_status(user_id)
        assert env.client.post("/me/moodle", headers=headers, json=fix).status_code == 409

    user_database.mark_user_active(user_id)
    assert env.client.post("/me/moodle", headers=headers, json=fix).status_code == 202
    assert env.app.onboarding_service.ran[-1] == (user_id, "new")
    assert user_database.get_decrypted_moodle_credentials(user_id)["moodle_url"] == "https://moodle.example.org"
    assert env.client.post("/me/moodle", headers=headers, json={**fix, "moodle_url": "ftp://x"}).status_code == 422


def test_blank_message_is_rejected(env):
    _, headers = sign_up_and_log_in(env.client)
    conversation_id = env.client.post("/conversations", headers=headers).json()["conversation_id"]

    blank = env.client.post(f"/conversations/{conversation_id}/messages", headers=headers, json={"content": "   "})

    assert blank.status_code == 422


def test_sync_now_needs_a_scheduled_account(env):
    user_id, headers = sign_up_and_log_in(env.client)

    assert env.client.post("/me/sync", headers=headers).status_code == 409

    env.app.moodle_scheduler.scheduled.add(user_id)
    assert env.client.post("/me/sync", headers=headers).status_code == 202


def test_passwords_are_hashed_with_a_salt():
    first = user_database.hash_password("secret-pass")
    second = user_database.hash_password("secret-pass")

    assert first != second
    assert "secret-pass" not in first
    assert user_database.verify_password("secret-pass", first)
    assert not user_database.verify_password("other-pass", first)
    assert not user_database.verify_password("x", "hashed_local_password_placeholder")


def test_real_application_class_exposes_what_the_api_uses():
    for name in ("indexing_progress", "start", "shutdown"):
        assert callable(getattr(Application, name))
