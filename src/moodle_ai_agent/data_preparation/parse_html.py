import os

from bs4 import BeautifulSoup
from markdownify import markdownify as md

from moodle_ai_agent.logger import logger


def html_to_markdown(html_content: str) -> str:
    """Parses html files and convert them into Markdown"""
    soup = BeautifulSoup(html_content, "html.parser")
    for element in soup(["script", "style", "nav", "footer", "noscript"]):
        element.decompose()

    for tag in soup.find_all(attrs={"align": True}):
        del tag["align"]

    markdown_out = md(str(soup), heading_style="ATX", bullets="-")

    lines = [line.strip() for line in markdown_out.splitlines()]
    cleaned_markdown = "\n".join([line for line in lines if line])

    return cleaned_markdown


def parse_html_directory(root_dir: str):
    """Walks through all subfolders, converts HTML files to Markdown,
    and deletes the original HTML files.
    """
    if not os.path.exists(root_dir):
        logger.error(f"Directory not found: {root_dir}")
        return

    converted_count = 0

    for dirpath, _, filenames in os.walk(root_dir):
        for filename in filenames:
            if filename.lower().endswith(".html"):
                file_path = os.path.join(dirpath, filename)
                file_name_wo_ext = os.path.splitext(filename)[0]
                output_path = os.path.join(dirpath, f"{file_name_wo_ext}.md")

                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        html_content = f.read()

                    markdown_text = html_to_markdown(html_content)

                    with open(output_path, "w", encoding="utf-8") as f:
                        f.write(markdown_text)

                    os.remove(file_path)

                    logger.info(
                        f"Converted and cleaned up: {file_path} -> {output_path}"
                    )
                    converted_count += 1

                except Exception as e:
                    logger.error(f"Failed to process {file_path}: {e}")

    logger.info(f"Batch processing complete. Total files converted: {converted_count}")


if __name__ == "__main__":
    target_directory = "src/moodle_ai_agent/data_ingestion/data"

    parse_html_directory(target_directory)