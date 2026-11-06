from pathlib import Path
from queue import Queue

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG
from moodle_ai_agent.logger import logger


class FolderWatcher(FileSystemEventHandler):

    def __init__(
        self,
        root_dir: Path,
        queue: Queue,
    ):
        super().__init__()

        self.root_dir = Path(root_dir).resolve()
        self.queue = queue

        self.observer = Observer()

    def start(self) -> None:

        if not self.root_dir.is_dir():
            raise FileNotFoundError(
                f"Data directory does not exist: {self.root_dir}"
            )

        self.observer.schedule(
            self,
            str(self.root_dir),
            recursive=True,
        )

        self.observer.start()

        logger.info(
            "Watching directory: %s",
            self.root_dir,
        )

    def stop(self) -> None:

        self.observer.stop()
        self.observer.join()

        logger.info("Folder watcher stopped.")

    def on_created(self, event: FileSystemEvent) -> None:
        self.handle_event(event)

    def on_modified(self, event: FileSystemEvent) -> None:
        self.handle_event(event)

    def on_moved(self, event: FileSystemEvent) -> None:

        if event.is_directory:
            return

        self.enqueue(Path(event.dest_path))

    def handle_event(self, event: FileSystemEvent) -> None:

        if event.is_directory:
            return

        self.enqueue(Path(event.src_path))

    def enqueue(self, file_path: Path) -> None:

        if file_path.suffix.lower() not in DATA_PREP_CONFIG["supported_extensions"]:
            return

        try:
            relative_path = file_path.resolve().relative_to(self.root_dir)
        except ValueError:
            logger.warning("File outside watched directory: %s", file_path)
            return

        if not relative_path.parts:
            return

        try:
            user_id = int(relative_path.parts[0])
        except ValueError:
            logger.warning(
                "Cannot determine user ID from file path: %s",
                file_path,
            )
            return

        self.queue.put((user_id, file_path))

        logger.info(
            "Queued file %s for user %s",
            file_path,
            user_id,
        )
