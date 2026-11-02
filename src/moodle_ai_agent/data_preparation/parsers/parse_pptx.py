from pathlib import Path

from pptx import Presentation
from langchain_core.documents import Document


def pptx_to_documents(file_path: Path) -> list[Document]:
    """Extract PPTX content into slide-level Documents."""

    presentation = Presentation(file_path)
    documents = []

    for slide_number, slide in enumerate(presentation.slides, start=1):
        content = []
        slide_title = ""

        for shape in slide.shapes:

            if shape.has_text_frame:
                text = shape.text.strip()

                if text:
                    if shape == slide.shapes.title:
                        slide_title = text

                    content.append(text)

            if shape.has_table:
                for row in shape.table.rows:
                    cells = [cell.text.strip() for cell in row.cells]
                    content.append(" | ".join(cells))

        if not content:
            continue

        documents.append(
            Document(
                page_content="\n\n".join(content),
                metadata={
                    "source": str(file_path),
                    "file_type": "pptx",
                    "slide": slide_number,
                    "title": slide_title,
                },
            )
        )

    return documents