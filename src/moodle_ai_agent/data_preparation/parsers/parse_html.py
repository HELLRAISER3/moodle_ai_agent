from pathlib import Path

from bs4 import BeautifulSoup
from markdownify import markdownify as md
from langchain_core.documents import Document

from moodle_ai_agent.logger import logger


def html_to_documents(file_path: Path) -> list[Document]:
    """Extract HTML content into heading-level Documents."""

    html_content = file_path.read_text(encoding="utf-8")

    soup = BeautifulSoup(html_content, "html.parser")

    for element in soup(["script", "style", "nav", "footer", "noscript"]):
        element.decompose()

    documents = []
    current_heading = "Introduction"
    current_content = []

    def save_section():
        if current_content:
            html_section = "".join(str(element) for element in current_content)

            markdown = md(
                html_section,
                heading_style="ATX",
                bullets="-",
            ).strip()

            if markdown:
                documents.append(
                    Document(
                        page_content=markdown,
                        metadata={
                            "source": str(file_path),
                            "file_type": "html",
                            "heading": current_heading,
                        },
                    )
                )

    try:
        root = soup.body or soup

        for element in root.find_all(
            ["h1", "h2", "h3", "h4", "h5", "h6", "p", "ul", "ol", "table"],
            recursive=True,
        ):
            if element.name.startswith("h"):
                save_section()
                current_heading = element.get_text(" ", strip=True)
                current_content = []
            else:
                current_content.append(element)

        save_section()

    except Exception:
        logger.exception(f"Failed to parse HTML file: {file_path}")

    return documents