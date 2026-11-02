import os

from pptx import Presentation

from moodle_ai_agent.logger import logger


def pptx_to_markdown(pptx_path: str) -> str:
    """Parses PPTX files and converts them into Markdown."""
    presentation = Presentation(pptx_path)
    markdown_parts = []

    for slide_number, slide in enumerate(presentation.slides, start=1):
        markdown_parts.append(f"# Slide {slide_number}")

        for shape in slide.shapes:
            if shape.has_text_frame:
                text = shape.text.strip()

                if text:
                    if shape == slide.shapes.title:
                        markdown_parts.append(f"## {text}")
                    else:
                        markdown_parts.append(text)

            if shape.has_table:
                table = shape.table
                rows = []

                for row in table.rows:
                    cells = [
                        cell.text.replace("\n", " ").strip()
                        for cell in row.cells
                    ]
                    rows.append(cells)

                if rows:
                    markdown_parts.append(
                        "| " + " | ".join(rows[0]) + " |"
                    )
                    markdown_parts.append(
                        "| " + " | ".join(["---"] * len(rows[0])) + " |"
                    )

                    for row in rows[1:]:
                        markdown_parts.append(
                            "| " + " | ".join(row) + " |"
                        )

    return "\n\n".join(markdown_parts)
