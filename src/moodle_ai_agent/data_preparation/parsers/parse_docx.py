from pathlib import Path

from docx import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph
from langchain_core.documents import Document


def docx_to_documents(file_path: Path) -> list[Document]:
    """Extract DOCX content into section-level Documents."""

    document = DocxDocument(file_path)
    documents = []

    current_heading = "Introduction"
    current_content = []
    paragraph_index = 0

    def save_section():
        if current_content:
            documents.append(
                Document(
                    page_content="\n\n".join(current_content),
                    metadata={
                        "source": str(file_path),
                        "file_type": "docx",
                        "heading": current_heading,
                    },
                )
            )

    for element in document.element.body:

        if element.tag.endswith("}p"):
            paragraph = Paragraph(element, document)
            text = paragraph.text.strip()

            if not text:
                continue

            style = paragraph.style.name if paragraph.style else ""

            if style.startswith("Heading") or style == "Title":
                save_section()

                current_heading = text
                current_content = []
            else:
                current_content.append(text)
                paragraph_index += 1

        elif element.tag.endswith("}tbl"):
            table = Table(element, document)

            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                current_content.append(" | ".join(cells))

    save_section()

    return documents