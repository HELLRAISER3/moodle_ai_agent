from pathlib import Path

from moodle_ai_agent.utils.load_config import load_config

CONFIG_PATH = Path(__file__).with_name("data_ingestion_config.yaml")

DATA_INGEST_CONFIG = load_config(str(CONFIG_PATH))