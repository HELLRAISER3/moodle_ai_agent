import json
from pathlib import Path

from moodle_ai_agent.logger import logger
from moodle_ai_agent.moodle.config.config import DATA_INGEST_CONFIG


def initialize_moodle(data_dir: Path, moodle_url: str):
    url = moodle_url.rstrip("/")
    parsed_url = url.split("://", 1)

    if len(parsed_url) != 2:
        raise ValueError("Invalid Moodle URL")

    protocol, domain_path = parsed_url

    if protocol not in ("http", "https"):
        raise ValueError("Moodle URL must use HTTP or HTTPS")

    domain, *path_parts = domain_path.split("/", 1)

    config = {
        "moodle_domain": domain,
        "moodle_path": f"/{path_parts[0]}" if path_parts else "/",
        "use_http": protocol == "http",
    }

    config_path = data_dir / "config.json"

    with config_path.open("w", encoding="utf-8") as f:
        json.dump(config, f, indent=4)

    logger.info("Initialized Moodle configuration at %s", config_path)


def create_workspace(user_id: int | str, moodle_url: str):
    data_dir = Path(DATA_INGEST_CONFIG["moodle"]["download_dir"]) / str(user_id)

    data_dir.mkdir(parents=True, exist_ok=True)

    initialize_moodle(data_dir, moodle_url)

    logger.info("Successfully created workspace at %s", data_dir)

    return data_dir