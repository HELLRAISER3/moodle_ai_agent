from datetime import datetime
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler

from moodle_ai_agent.workers.moodle_dl_worker import MoodleWorker
from moodle_ai_agent.moodle.config.config import DATA_INGEST_CONFIG
from moodle_ai_agent.logger import logger


class MoodleScheduler:
    def __init__(self):

        self.scheduler = BackgroundScheduler()

        self.worker = MoodleWorker()

        self.polling_interval = DATA_INGEST_CONFIG["sync"]["polling_interval"]

    def start(self):
        self.scheduler.start()
        logger.info("Moodle scheduler started.")

    def add_user(self, user_id: str):

        download_dir = Path(DATA_INGEST_CONFIG["moodle"]["download_dir"]) / str(user_id)

        self.scheduler.add_job(
            func=self.worker.synchronize,
            trigger="interval",
            seconds=self.polling_interval,
            args=[user_id, download_dir],
            id=f"moodle_sync_{user_id}",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )

        logger.info(
            "Scheduled Moodle synchronization for user %s.",
            user_id,
        )

    def run_now(self, user_id: int) -> bool:
        """Run a user's scheduled sync as soon as possible. The scheduler never
        overlaps two syncs of the same user. False if the user is not scheduled."""
        job = self.scheduler.get_job(f"moodle_sync_{user_id}")

        if job is None:
            return False

        job.modify(next_run_time=datetime.now(self.scheduler.timezone))

        return True

    def remove_user(self, user_id: str):

        job_id = f"moodle_sync_{user_id}"

        if self.scheduler.get_job(job_id):
            self.scheduler.remove_job(job_id)

            logger.info(
                "Removed Moodle synchronization for user %s.",
                user_id,
            )

    def shutdown(self):
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)

        logger.info("Moodle scheduler stopped.")