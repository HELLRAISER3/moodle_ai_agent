from moodle_ai_agent.application.schemas.user import User
from moodle_ai_agent.application.user_database import add_user, update_user_status
from moodle_ai_agent.application.workspace import create_workspace
from moodle_ai_agent.moodle.run_moodle import run_moodle_dl
from moodle_ai_agent.workers.moodle_dl_scheduler import MoodleScheduler

from moodle_ai_agent.logger import logger

class Onboarding:
    def __init__(self, moodle_scheduler: MoodleScheduler):
        self.moodle_scheduler = moodle_scheduler

    def onboard(self, payload: User):
        user_id = add_user(email=payload.email,
                        app_password=payload.app_password,
                        moodle_login=payload.moodle_login,
                        moodle_pass=payload.moodle_pass,
                        moodle_url=payload.moodle_url)
        try:
            data_dir = create_workspace(user_id, payload.moodle_url)

            moodle_init_args = [
                "--username", payload.moodle_login,
                "--password", payload.moodle_pass,
                "--new-token",
            ]
            # init run
            run_moodle_dl(data_dir, moodle_init_args)
            # init sync
            run_moodle_dl(data_dir, [])

            update_user_status(user_id, "active")

            self.moodle_scheduler.add_user(user_id)

            return user_id
        except Exception as e:
            logger.exception(f"Exception occured when onboarding user: {e}")
            update_user_status(user_id, "error")
            raise
    


        