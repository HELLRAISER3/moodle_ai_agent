import pytest
from unittest.mock import Mock, call

import moodle_ai_agent.application.onboarding as onboarding_module

from moodle_ai_agent.application.onboarding import Onboarding
from moodle_ai_agent.application.schemas.user import User


def test_onboarding_fails_when_initial_sync_fails(monkeypatch, tmp_path):

    # Arrange
    scheduler = Mock()

    user_database = onboarding_module.user_database

    add_user = Mock(return_value=42)
    mark_pending = Mock()
    mark_authenticating = Mock()
    mark_syncing = Mock()
    mark_action_required = Mock()
    mark_error = Mock()
    mark_active = Mock()

    monkeypatch.setattr(user_database, "add_user", add_user)
    monkeypatch.setattr(user_database, "mark_user_pending", mark_pending)
    monkeypatch.setattr(user_database, "mark_user_authenticating", mark_authenticating)
    monkeypatch.setattr(user_database, "mark_user_syncing", mark_syncing)
    monkeypatch.setattr(user_database, "mark_user_action_required", mark_action_required)
    monkeypatch.setattr(user_database, "mark_user_error", mark_error)
    monkeypatch.setattr(user_database, "mark_user_active", mark_active)

    create_workspace = Mock(return_value=tmp_path)
    monkeypatch.setattr(
        onboarding_module,
        "create_workspace",
        create_workspace,
    )

    run_moodle_dl = Mock(side_effect=[0, 1])
    monkeypatch.setattr(
        onboarding_module,
        "run_moodle_dl",
        run_moodle_dl,
    )

    payload = User(
        email="test@example.com",
        app_password="test-app-password",
        moodle_login="test-login",
        moodle_pass="test-password",
        moodle_url="https://example.com",
    )

    onboarding = Onboarding(moodle_scheduler=scheduler)

    # Act + Assert
    with pytest.raises(
        RuntimeError,
        match="Initial Moodle synchronization failed",
    ):
        onboarding.onboard(payload)

    # User was registered.
    add_user.assert_called_once()

    # Workspace was created.
    create_workspace.assert_called_once_with(
        42,
        payload.moodle_url,
    )

    # Moodle-DL was called twice:
    # 1. Obtain token.
    # 2. Initial synchronization.
    assert run_moodle_dl.call_args_list == [
        call(
            tmp_path,
            [
                "--username",
                payload.moodle_login,
                "--password",
                payload.moodle_pass,
                "--new-token",
            ],
        ),
        call(tmp_path, []),
    ]

    # Status transitions.
    mark_pending.assert_called_once_with(42)
    mark_authenticating.assert_called_once_with(42)
    mark_syncing.assert_called_once_with(42)

    mark_error.assert_called_once_with(42)
    mark_action_required.assert_not_called()
    mark_active.assert_not_called()

    # Failed onboarding must not register the user in the scheduler.
    scheduler.add_user.assert_not_called()