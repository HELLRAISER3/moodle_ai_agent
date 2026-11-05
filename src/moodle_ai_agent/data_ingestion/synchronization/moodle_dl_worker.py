import time
from pathlib import Path

from moodle_ai_agent.data_ingestion.config.config import DATA_INGEST_CONFIG
from moodle_ai_agent.data_ingestion.moodle_scraper.scraper import run_moodle_dl
from moodle_ai_agent.logger import logger


scraper_config = DATA_INGEST_CONFIG["moodle_scrapper"]
sync_config = DATA_INGEST_CONFIG["sync"]

class MoodleWorker():
    def _synchronize(self) -> None:
        download_dir = Path(scraper_config["download_dir"]).resolve()
        moodle_config = download_dir / "config.json"

        if not moodle_config.exists():
            raise RuntimeError(
                "Moodle-DL is not initialized. Run scraper.py once first."
            )

        logger.info("Checking Moodle for updates...")

        exit_code = run_moodle_dl(download_dir, [])

        if exit_code != 0:
            raise RuntimeError(
                f"Moodle-DL synchronization failed with exit code {exit_code}"
            )

        logger.info("Moodle synchronization completed.")


    def start_worker(self) -> None:
        logger.info("Moodle background worker started.")

        while True:
            try:
                self.synchronize()

            except Exception:
                logger.exception("Synchronization failed.")

            logger.info(
                "Next synchronization in %d minutes.",
                sync_config["polling_interval"] // 60,
            )

            try:
                time.sleep(sync_config["polling_interval"])
            except KeyboardInterrupt:
                logger.info("Worker stopped.")
                break


if __name__ == "__main__":
    try:
        worker = MoodleWorker()
        worker.start_worker()
    except KeyboardInterrupt:
        logger.info("Worker stopped.")