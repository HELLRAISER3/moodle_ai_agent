from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG
from moodle_ai_agent.data_preparation.file_processing_jobs_database import (
    register_file_job,
)
from moodle_ai_agent.utils.file_size import get_file_size
from moodle_ai_agent.logger import logger


class FolderWatcher(FileSystemEventHandler):
    def __init__(self, root_dir: Path, queue):
        super().__init__()

        self.root_dir = Path(root_dir).resolve()
        self.queue = queue
        self.observer = Observer()

    def start(self):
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

        logger.info("Watching directory: %s", self.root_dir)

    def stop(self):
        if self.observer.is_alive():
            self.observer.stop()
            self.observer.join()

        logger.info("Folder watcher stopped.")

    def scan_existing(self):
        """Register files already on disk, e.g. downloaded while the app was down.

        Unchanged files are skipped by the jobs database, so this is cheap
        after the first run. Smallest files go first so the first documents
        become searchable quickly.
        """
        supported = DATA_PREP_CONFIG["supported_extensions"]
        candidates = []

        for path in self.root_dir.rglob("*"):
            if path.suffix.lower() not in supported:
                continue

            try:
                if path.is_file():
                    candidates.append((path.stat().st_size, path))
            except OSError:
                continue

        candidates.sort(key=lambda item: item[0])

        queued = sum(self.enqueue(path) for _, path in candidates)

        logger.info("Startup scan queued %s new or changed files.", queued)

    def on_created(self, event: FileSystemEvent):
        self.handle_event(event)

    def on_modified(self, event: FileSystemEvent):
        self.handle_event(event)

    def on_moved(self, event: FileSystemEvent):
        if not event.is_directory:
            self.enqueue(Path(event.dest_path))

    def handle_event(self, event: FileSystemEvent):
        if not event.is_directory:
            self.enqueue(Path(event.src_path))

    def enqueue(self, file_path: Path) -> bool:
        """Queue a file for processing. Returns True if a job was queued."""
        if file_path.suffix.lower() not in DATA_PREP_CONFIG["supported_extensions"]:
            return False

        try:
            file_path = file_path.resolve()
            relative_path = file_path.relative_to(self.root_dir)
        except ValueError:
            logger.warning("File outside watched directory: %s", file_path)
            return False

        if len(relative_path.parts) < 2:
            return False

        user_id = relative_path.parts[0]

        if not user_id.isdigit():
            logger.warning("Invalid user directory: %s", user_id)
            return False

        if not file_path.is_file():
            return False

        try:
            stat = file_path.stat()

            job_id = register_file_job(
                user_id=user_id,
                file_path=str(file_path),
                file_size=stat.st_size,
                file_mtime_ns=stat.st_mtime_ns,
            )

            if job_id is None:
                return False

            self.queue.put(job_id)

            logger.debug(
                "Registered processing job %s for %s",
                job_id,
                file_path,
            )

            return True

        except FileNotFoundError:
            # File may have disappeared during a move/delete operation.
            logger.debug("File disappeared before registration: %s", file_path)

        except Exception:
            logger.exception("Failed to register file: %s", file_path)

        return False