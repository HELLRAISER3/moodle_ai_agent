from moodle_ai_agent.application.schemas.user import User
import moodle_ai_agent.application.databases.user_database as user_database 
from moodle_ai_agent.application.workspace import create_workspace
from moodle_ai_agent.moodle.run_moodle import run_moodle_dl
from moodle_ai_agent.workers.moodle_dl_scheduler import MoodleScheduler

from moodle_ai_agent.logger import logger


class Onboarding:
    def __init__(self, moodle_scheduler: MoodleScheduler):
        self.moodle_scheduler = moodle_scheduler

    def register(self, payload: User) -> int:
        """Create the account. Raises ValueError if the email is taken."""
        return user_database.add_user(
            email=payload.email,
            app_password=payload.app_password,
            moodle_login=payload.moodle_login,
            moodle_pass=payload.moodle_pass,
            moodle_url=payload.moodle_url,
        )

    def onboard(self, payload: User):
        user_id = self.register(payload)
        self.run(user_id, payload)

        return user_id

    def run(self, user_id: int, payload: User) -> None:
        """Connect to Moodle and download the first batch of files. Slow:
        run it in the background and follow the user's status."""
        failure_status_set = False

        try:
            user_database.mark_user_pending(user_id)

            data_dir = create_workspace(user_id, payload.moodle_url)

            # Obtain Moodle token
            user_database.mark_user_authenticating(user_id)

            moodle_init_args = [
                "--username", payload.moodle_login,
                "--password", payload.moodle_pass,
                "--new-token",
            ]

            exit_code = run_moodle_dl(data_dir, moodle_init_args)

            if exit_code != 0:
                user_database.mark_user_action_required(user_id)
                failure_status_set = True
                raise RuntimeError("Failed to obtain Moodle token")

            # Initial Moodle synchronization
            user_database.mark_user_syncing(user_id)

            exit_code = run_moodle_dl(data_dir, [])

            if exit_code != 0:
                user_database.mark_user_error(user_id)
                failure_status_set = True
                raise RuntimeError("Initial Moodle synchronization failed")

            user_database.mark_user_active(user_id)
            self.moodle_scheduler.add_user(user_id)

        except Exception:
            logger.exception(
                "Exception occurred when onboarding user %s",
                user_id,
            )

            if not failure_status_set:
                user_database.mark_user_error(user_id)

            raise
        