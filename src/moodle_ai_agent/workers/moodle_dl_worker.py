from pathlib import Path

from moodle_ai_agent.moodle.run_moodle import run_moodle_dl
from moodle_ai_agent.logger import logger


class MoodleWorker:
    def synchronize(self, user_id: int, download_dir: Path) -> None:

        download_dir = download_dir.resolve()
        moodle_config = download_dir / "config.json"

        if not moodle_config.exists():
            raise RuntimeError(
                f"Moodle-DL is not initialized for user {user_id}."
            )

        logger.info("Synchronizing Moodle for user %s...", user_id)

        exit_code = run_moodle_dl(download_dir, [])

        if exit_code != 0:
            raise RuntimeError(
                f"Moodle synchronization failed for user {user_id}. "
                f"Exit code: {exit_code}"
            )

        logger.info(
            "Moodle synchronization completed for user %s.",
            user_id,
        )
