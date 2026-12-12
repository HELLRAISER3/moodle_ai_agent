import subprocess
import sys
from pathlib import Path

from moodle_ai_agent.logger import logger

MOODLE_DL_TIMEOUT_SECONDS = 10 * 60
TIMEOUT_EXIT_CODE = -1
SENSITIVE_FLAGS = {"--password"}


def _moodle_dl_command() -> list[str]:
    # moodle-dl behind our download policy (supported file types and the
    # per-course size budget), run by the same Python environment as the app.
    return [sys.executable, "-m", "moodle_ai_agent.moodle.moodle_dl_runner"]


def _redact(command: list[str]) -> str:
    redacted = []
    hide_next = False

    for argument in command:
        if hide_next:
            redacted.append("***")
            hide_next = False
            continue

        redacted.append(argument)
        hide_next = argument in SENSITIVE_FLAGS

    return " ".join(redacted)


def run_moodle_dl(download_dir: Path, arguments: list[str]) -> int:
    command = [
        *_moodle_dl_command(),
        "--path",
        str(download_dir),
        "--ignore-ytdl-errors",
        *[str(arg) for arg in arguments],
    ]

    logger.info("Running: %s", _redact(command))

    try:
        result = subprocess.run(
            command,
            timeout=MOODLE_DL_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        logger.error("Moodle-DL synchronization timed out.")
        return TIMEOUT_EXIT_CODE

    return result.returncode