import os
import re
from urllib.parse import urlparse, parse_qs

from youtube_transcript_api import YouTubeTranscriptApi

from moodle_ai_agent.logger import logger


def extract_video_id(url: str) -> str:
    """Extracts YouTube video ID from a URL."""

    parsed = urlparse(url)

    if parsed.hostname in ("youtu.be", "www.youtu.be"):
        return parsed.path.lstrip("/")

    if parsed.hostname and "youtube.com" in parsed.hostname:
        if parsed.path == "/watch":
            return parse_qs(parsed.query).get("v", [""])[0]

        if parsed.path.startswith(("/embed/", "/shorts/")):
            return parsed.path.split("/")[2]

    if re.fullmatch(r"[a-zA-Z0-9_-]{11}", url):
        return url

    raise ValueError(f"Invalid YouTube URL: {url}")


def format_timestamp(seconds: float) -> str:
    """Converts seconds into HH:MM:SS format."""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    seconds = int(seconds % 60)

    return f"{hours:02}:{minutes:02}:{seconds:02}"


def youtube_to_markdown(video_url: str, language: str = "en") -> str:
    """Extracts YouTube transcript and converts it into Markdown."""

    video_id = extract_video_id(video_url)

    api = YouTubeTranscriptApi()
    transcript = api.fetch(video_id, languages=[language])

    markdown_parts = [
        f"# YouTube Lecture",
        f"Source: {video_url}",
        f"Language: {transcript.language}",
        f"Auto-generated: {transcript.is_generated}",
        "",
        "## Transcript",
        ""
    ]

    for snippet in transcript:
        timestamp = format_timestamp(snippet.start)

        markdown_parts.append(
            f"[{timestamp}] {snippet.text}"
        )

    return "\n".join(markdown_parts)


def parse_youtube_video(video_url: str, output_dir: str):
    """Extracts transcript and saves it as Markdown."""

    os.makedirs(output_dir, exist_ok=True)

    try:
        video_id = extract_video_id(video_url)

        markdown_text = youtube_to_markdown(video_url)

        output_path = os.path.join(
            output_dir,
            f"{video_id}.md"
        )

        with open(output_path, "w", encoding="utf-8") as f:
            f.write(markdown_text)

        logger.info(f"YouTube transcript saved: {output_path}")

    except Exception as e:
        logger.error(f"Failed to extract YouTube transcript: {e}")


if __name__ == "__main__":
    video_url = "https://www.youtube.com/watch?v=VIDEO_ID"

    target_directory = "src/moodle_ai_agent/data_ingestion/data"

    parse_youtube_video(video_url, target_directory)
