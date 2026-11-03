import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from moodle_ai_agent.data_ingestion.config.config import DATA_INGEST_CONFIG
from moodle_ai_agent.logger import logger

config = DATA_INGEST_CONFIG["moodle_scrapper"]


def run_moodle_dl(download_dir: Path, arguments: list[str]) -> int:
    executable = shutil.which("moodle-dl")

    if executable is None:
        executable_path = Path(sys.executable).parent / "moodle-dl.exe"

        if not executable_path.exists():
            raise RuntimeError(
                "Moodle-DL executable not found in the active Python environment."
            )

        executable = str(executable_path)

    command = [
        executable,
        "--path",
        str(download_dir),
        "--ignore-ytdl-errors",
        *arguments,
    ]

    print(f"Running: {' '.join(command)}")

    try: 
        result = subprocess.run(command, 
                                timeout= 10 * 60, 
                                check=False)
    except subprocess.TimeoutExpired:
        logger.error("Moodle-DL synchronization timed out.")

    return result.returncode