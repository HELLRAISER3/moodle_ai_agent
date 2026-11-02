from src.moodle_ai_agent.enviroment_config import OPENROUTER_API_KEY
from moodle_ai_agent.logger import logger

from openai import OpenAI

import os
import shutil
import subprocess


class OpenAITranscribier():
    VIDEO_EXTENSIONS = {
        ".mp4",
        ".mov",
        ".avi",
        ".mkv",
        ".webm",
        ".m4v",
        ".mpeg",
        ".mpg",
    }
    MAX_DURATION_SECONDS = 30 * 60

    def __init__(self):

        client = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key = OPENROUTER_API_KEY
        )

    def transcribe_media()        




import os
import shutil
import subprocess
from pathlib import Path

from moodle_ai_agent.logger import logger


VIDEO_EXTENSIONS = {
    ".mp4",
    ".mov",
    ".avi",
    ".mkv",
    ".webm",
    ".m4v",
    ".mpeg",
    ".mpg",
}

MAX_DURATION_SECONDS = 30 * 60
AUDIO_BITRATE = "64k"
AUDIO_SAMPLE_RATE = "16000"


def video_to_audio(
    video_path: str,
    output_path: str,
    max_duration: int = MAX_DURATION_SECONDS,
):
    """Extracts audio from a video and converts it into MP3."""

    command = [
        "ffmpeg",
        "-y",
        "-i", video_path,
        "-t", str(max_duration),
        "-vn",
        "-ac", "1",
        "-ar", AUDIO_SAMPLE_RATE,
        "-b:a", AUDIO_BITRATE,
        "-f", "mp3",
        output_path,
    ]

    subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True,
    )


def parse_video_directory(root_dir: str):
    """Walks through all subfolders and extracts audio from videos."""

    if not os.path.exists(root_dir):
        logger.error(f"Directory not found: {root_dir}")
        return

    if shutil.which("ffmpeg") is None:
        logger.error("FFmpeg is not installed or missing from PATH.")
        return

    converted_count = 0

    for dirpath, _, filenames in os.walk(root_dir):
        for filename in filenames:

            if Path(filename).suffix.lower() not in VIDEO_EXTENSIONS:
                continue

            file_path = os.path.join(dirpath, filename)

            output_path = os.path.join(
                dirpath,
                f"{Path(filename).stem}.mp3",
            )

            if os.path.exists(output_path):
                logger.info(f"Skipping existing audio: {output_path}")
                continue

            try:
                video_to_audio(file_path, output_path)

                logger.info(
                    f"Audio extracted: {file_path} -> {output_path}"
                )

                converted_count += 1

            except subprocess.CalledProcessError as e:
                logger.error(
                    f"FFmpeg failed for {file_path}: {e.stderr}"
                )

            except Exception as e:
                logger.error(
                    f"Failed to process {file_path}: {e}"
                )

    logger.info(
        f"Batch processing complete. "
        f"Total videos converted: {converted_count}"
    )


if __name__ == "__main__":
    target_directory = (
        "src/moodle_ai_agent/data_ingestion/data"
    )

    parse_video_directory(target_directory)
