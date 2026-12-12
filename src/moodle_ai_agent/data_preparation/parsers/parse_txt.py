from pathlib import Path

from langchain_core.documents import Document


def txt_to_documents(file_path: Path) -> list[Document]:
    """Extract a plain-text file into a single Document (chunked later)."""

    raw = file_path.read_bytes()

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Course files written on Windows are often cp1251 (Cyrillic).
        text = raw.decode("cp1251", errors="replace")

    text = text.strip()

    if not text:
        return []

    return [
        Document(
            page_content=text,
            metadata={
                "source": str(file_path),
                "file_type": "txt",
            },
        )
    ]
