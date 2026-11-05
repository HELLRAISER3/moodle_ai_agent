import time
from pathlib import Path
from queue import Queue
from threading import Thread, Lock

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG
from moodle_ai_agent.data_ingestion.config.config import DATA_INGEST_CONFIG
from moodle_ai_agent.pipelines.data_preparation_pipeline import prepare_file
from moodle_ai_agent.logger import logger


class FileWatcher(FileSystemEventHandler):

    def __init__(self):
        self.queue = Queue()
        self.pending = set()
        self.lock = Lock()

        self.worker = Thread(
            target=self.worker_loop,
            daemon=True,
        )
        self.worker.start()

    def on_created(self, event: FileSystemEvent) -> None:
        self.handle_event(event)

    def on_modified(self, event: FileSystemEvent) -> None:
        self.handle_event(event)

    def on_moved(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self.enqueue(Path(event.dest_path))

    def handle_event(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return

        self.enqueue(Path(event.src_path))

    def enqueue(self, file_path: Path) -> None:
        if file_path.suffix.lower() not in DATA_PREP_CONFIG["supported_extensions"]:
            return

        with self.lock:
            if file_path in self.pending:
                return

            self.pending.add(file_path)
            self.queue.put(file_path)

        logger.info(f"Queued file: {file_path}")

    def worker_loop(self) -> None:
        while True:
            file_path = self.queue.get()

            try:
                if file_path.exists():
                    logger.info(f"Processing file: {file_path}")
                    docs = prepare_file(file_path)

                    # chunks = chunk_documents(docs)
                    # embeddings = self.embedder.embed_documents(
                    #     [chunk.page_content for chunk in chunks]
                    # )

                    # self.vector_store.replace_file_chunks(
                    #     source=str(file_path),
                    #     chunks=chunks,
                    #     embeddings=embeddings,
                    # )
                    
                    logger.info(f"Docs extracted from {file_path}: {docs}")

            except Exception:
                logger.exception(f"Failed to process file: {file_path}")

            finally:
                with self.lock:
                    self.pending.discard(file_path)

                self.queue.task_done()


def main() -> None:
    download_dir = Path(
        DATA_INGEST_CONFIG["moodle_scrapper"]["download_dir"]
    )

    if not download_dir.is_dir():
        raise FileNotFoundError(
            f"Data directory does not exist: {download_dir}"
        )

    handler = FileWatcher()
    observer = Observer()

    observer.schedule(
        handler,
        str(download_dir),
        recursive=True,
    )

    observer.start()
    logger.info(f"Watching directory: {download_dir}")

    try:
        while True:
            time.sleep(1)

    except KeyboardInterrupt:
        logger.info("Stopping file watcher...")
        observer.stop()

    observer.join()


if __name__ == "__main__":
    main()
