import os

from docx import Document

from moodle_ai_agent.logger import logger


def docx_to_markdown(docx_path: str) -> str:
    """Parses DOCX files and converts them into Markdown."""
    document = Document(docx_path)
    markdown_parts = []

    for element in document.element.body:
        if element.tag.endswith("}p"):
            from docx.text.paragraph import Paragraph

            paragraph = Paragraph(element, document)
            text = paragraph.text.strip()

            if not text:
                continue

            style = paragraph.style.name if paragraph.style else ""

            if style.startswith("Heading"):
                try:
                    level = int(style.replace("Heading", "").strip())
                    markdown_parts.append(f"{'#' * level} {text}")
                except ValueError:
                    markdown_parts.append(text)

            elif style == "Title":
                markdown_parts.append(f"# {text}")

            else:
                markdown_parts.append(text)

        elif element.tag.endswith("}tbl"):
            from docx.table import Table

            table = Table(element, document)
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


def parse_docx_directory(root_dir: str):
    """Walks through all subfolders, converts DOCX files to Markdown,
    and deletes the original DOCX files.
    """
    if not os.path.exists(root_dir):
        logger.error(f"Directory not found: {root_dir}")
        return

    converted_count = 0

    for dirpath, _, filenames in os.walk(root_dir):
        for filename in filenames:
            if filename.lower().endswith(".docx"):
                file_path = os.path.join(dirpath, filename)
                file_name_wo_ext = os.path.splitext(filename)[0]
                output_path = os.path.join(dirpath, f"{file_name_wo_ext}.md")

                try:
                    markdown_text = docx_to_markdown(file_path)

                    with open(output_path, "w", encoding="utf-8") as f:
                        f.write(markdown_text)

                    os.remove(file_path)

                    logger.info(
                        f"Converted and cleaned up: {file_path} -> {output_path}"
                    )
                    converted_count += 1

                except Exception as e:
                    logger.error(f"Failed to process {file_path}: {e}")

    logger.info(
        f"Batch processing complete. Total files converted: {converted_count}"
    )


if __name__ == "__main__":
    target_directory = "src/moodle_ai_agent/data_ingestion/data"

    parse_docx_directory(target_directory)
