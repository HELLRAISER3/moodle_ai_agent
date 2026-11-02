import yaml
from pathlib import Path

from moodle_ai_agent.logger import logger


def load_config(config_path: str = "config.yaml") -> dict:
    """Loads a YAML configuration file into a Python dictionary."""

    path = Path(config_path)

    if not path.exists():
        logger.error(f"Config file not found: {config_path}")
        raise FileNotFoundError(config_path)

    try:
        with open(path, "r", encoding="utf-8") as file:
            config = yaml.safe_load(file)

        if config is None:
            return {}

        if not isinstance(config, dict):
            raise ValueError("YAML configuration must contain a dictionary.")

        return config

    except yaml.YAMLError as e:
        logger.error(f"Failed to parse YAML config: {e}")
        raise