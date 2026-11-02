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


def parse_pptx_directory(root_dir: str):
    """Walks through all subfolders, converts PPTX files to Markdown,
    and deletes the original PPTX files.
    """
    if not os.path.exists(root_dir):
        logger.error(f"Directory not found: {root_dir}")
        return

    converted_count = 0

    for dirpath, _, filenames in os.walk(root_dir):
        for filename in filenames:
            if filename.lower().endswith(".pptx"):
                file_path = os.path.join(dirpath, filename)
                file_name_wo_ext = os.path.splitext(filename)[0]
                output_path = os.path.join(dirpath, f"{file_name_wo_ext}.md")

                try:
                    markdown_text = pptx_to_markdown(file_path)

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

    parse_pptx_directory(target_directory)
