import time
from pathlib import Path

from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG
from moodle_ai_agent.data_ingestion.config.config import DATA_INGEST_CONFIG

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from moodle_ai_agent.pipelines.data_preparation_pipeline import prepare_file
from moodle_ai_agent.logger import logger


class FileWatcher(FileSystemEventHandler):

    def on_created(self, event: FileSystemEvent) -> None:
        self.handle_event(event)
    
    def on_modified(self, event: FileSystemEvent) -> None:
        self.handle_event(event)

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.process(Path(event.dest_path))

    def handle_event(self, event: FileSystemEvent) -> None: 
        if event.is_directory:
            return

        self.process(Path(event.src_path))

    @staticmethod
    def process(file_path: Path) -> None:
        if file_path.suffix.lower() not in DATA_PREP_CONFIG["supported_extensions"]:
            return

        logger.info(f"Detected file change: {file_path}")

        try:
            prepare_file(file_path)
        except Exception:
            logger.exception(f"Failed to process file: {file_path}")


def main() -> None:
    if not DATA_INGEST_CONFIG["moodle_scrapper"]["download_dir"].exists():
        raise FileNotFoundError(f"Data directory does not exist: {DATA_INGEST_CONFIG["moodle_scrapper"]["download_dir"]}")

    observer = Observer()
    observer.schedule(
        FileWatcher(),
        str(DATA_INGEST_CONFIG["moodle_scrapper"]["download_dir"]),
        recursive=True,
    )

    observer.start()
    logger.info(f"Watching directory: {DATA_INGEST_CONFIG["moodle_scrapper"]["download_dir"]}")

    try:
        while True:
            time.sleep(1)

    except KeyboardInterrupt:
        logger.info("Stopping file watcher...")
        observer.stop()

    observer.join()


if __name__ == "__main__":
    main()