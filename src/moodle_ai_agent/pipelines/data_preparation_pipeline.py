from moodle_ai_agent.logger import logger

from moodle_ai_agent.data_preparation.parse_html import html_to_markdown
from moodle_ai_agent.data_preparation.parse_docx import docx_to_markdown
from moodle_ai_agent.data_preparation.parse_pptx import pptx_to_markdown
from moodle_ai_agent.data_preparation.chunking import _

from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG

import os 
from pathlib import Path

PARSERS = {
    ".html" : html_to_markdown,
    ".docx": docx_to_markdown,
    ".doc": docx_to_markdown,
    ".pptx": pptx_to_markdown
}

def data_preparation(input_dir: Path, output_dir: Path) -> None:

    output_dir.mkdir(parents=True, exist_ok=True)

    for file_path in input_dir.rglob("*"):
        if not file_path.is_file():
            continue

        ext = file_path.suffix.lower()

        if ext not in PARSERS:
            logger.warning(f"Unsupported file extension: {ext}")
            continue
        
        parser = PARSERS.get(ext)

        try: 
            relative_path = file_path.relative_to(input_dir)
            output_path = (output_dir / relative_path).with_suffix(".md")
            output_path.parent.mkdir(parents=True, exist_ok=True)

            markdown = parser(file_path)

            with open(output_path, "w") as f:
                f.write(markdown)
        except Exception:
            logger.exception(f"Failed to process: {file_path}")


if __name__ == "__main__":
    input_dir = "src/moodle_ai_agent/data_ingestion/data"
    output_dir = "src/moodle_ai_agent/data_ingestion/data_processed"



    