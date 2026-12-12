from pathlib import Path
import threading

import pymupdf
from langchain_core.documents import Document

from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG

# PyMuPDF is not thread-safe, and ingestion runs several worker threads.
_PDF_LOCK = threading.Lock()

TOC_MAX_LEVEL = 2


def is_book(total_pages: int, size_bytes: int, max_pages: int, max_bytes: int) -> bool:
    """Big PDFs (textbooks) are not worth embedding page by page."""
    return total_pages > max_pages or size_bytes > max_bytes


def format_toc(toc: list, max_chars: int) -> str:
    """The PDF's own bookmarks as an indented outline, limited to max_chars."""
    lines = []
    length = 0

    for level, title, page in toc:
        if level > TOC_MAX_LEVEL:
            continue

        line = f"{'  ' * (level - 1)}{title.strip()} (p. {page})"

        if length + len(line) > max_chars:
            break

        lines.append(line)
        length += len(line) + 1

    return "\n".join(lines)


def _page_document(pdf, page_number: int, file_path: Path, total_pages: int, partial: bool):
    text = pdf[page_number - 1].get_text("text", sort=True).strip()

    if not text:
        return None

    metadata = {
        "source": str(file_path),
        "file_type": "pdf",
        "page": page_number,
        "total_pages": total_pages,
    }

    if partial:
        metadata["partial_index"] = True

    return Document(page_content=text, metadata=metadata)


def pdf_to_documents(file_path: Path) -> list[Document]:
    """Extract a PDF into page-level Documents.

    Small PDFs are indexed whole. A big PDF (textbook) only gets a "book card":
    its title, its table of contents and its first few pages.
    """
    limits = DATA_PREP_CONFIG["pdf"]
    documents = []

    with _PDF_LOCK, pymupdf.open(file_path) as pdf:
        total_pages = len(pdf)

        book = is_book(
            total_pages=total_pages,
            size_bytes=file_path.stat().st_size,
            max_pages=limits["max_full_index_pages"],
            max_bytes=int(limits["max_full_index_mb"] * 1024 * 1024),
        )

        if book:
            title = (pdf.metadata or {}).get("title") or file_path.stem
            toc = format_toc(pdf.get_toc(), limits["book_toc_max_chars"])
            overview = f"Textbook: {title}\nPages: {total_pages}"

            if toc:
                overview += f"\n\nTable of contents:\n{toc}"

            documents.append(
                Document(
                    page_content=overview,
                    metadata={
                        "source": str(file_path),
                        "file_type": "pdf",
                        "heading": "Textbook overview",
                        "total_pages": total_pages,
                        "partial_index": True,
                    },
                )
            )

        page_numbers = range(
            1, (min(limits["book_first_pages"], total_pages) if book else total_pages) + 1
        )

        for page_number in page_numbers:
            document = _page_document(pdf, page_number, file_path, total_pages, partial=book)

            if document is not None:
                documents.append(document)

    return documents
