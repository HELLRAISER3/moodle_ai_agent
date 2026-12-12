import asyncio
from types import SimpleNamespace

import pymupdf
import pytest

from moodle_ai_agent.data_preparation import data_preparation
from moodle_ai_agent.data_preparation.config.config import DATA_PREP_CONFIG
from moodle_ai_agent.data_preparation.parsers.parse_pdf import (
    format_toc,
    is_book,
    pdf_to_documents,
)
from moodle_ai_agent.data_preparation.parsers.parse_txt import txt_to_documents
from moodle_ai_agent.moodle.download_policy import (
    MB,
    DownloadPolicy,
    apply_policy,
    select_files,
)
from moodle_ai_agent.moodle.moodle_dl_runner import install_download_policy

# ---------------------------------------------------------------- PDF rule


def test_pdf_is_a_book_when_over_either_limit():
    assert not is_book(100, 5 * MB, max_pages=100, max_bytes=5 * MB)
    assert is_book(101, MB, max_pages=100, max_bytes=5 * MB)
    assert is_book(10, 5 * MB + 1, max_pages=100, max_bytes=5 * MB)


def test_toc_is_indented_limited_in_depth_and_in_size():
    toc = [
        [1, "Chapter 1", 5],
        [2, "Section 1.1", 6],
        [3, "Too deep", 7],
        [1, "Chapter 2", 30],
    ]

    assert format_toc(toc, 1000) == "Chapter 1 (p. 5)\n  Section 1.1 (p. 6)\nChapter 2 (p. 30)"
    assert format_toc(toc, 30) == "Chapter 1 (p. 5)"
    assert format_toc([], 1000) == ""


@pytest.fixture
def small_limits(monkeypatch):
    monkeypatch.setitem(
        DATA_PREP_CONFIG,
        "pdf",
        {
            "max_full_index_pages": 10,
            "max_full_index_mb": 5,
            "book_first_pages": 2,
            "book_toc_max_chars": 500,
        },
    )


def make_pdf(path, pages, toc=None):
    document = pymupdf.open()

    for number in range(1, pages + 1):
        document.new_page().insert_text((72, 72), f"content of page {number}")

    if toc:
        document.set_toc(toc)

    document.save(path)
    document.close()


def test_real_textbook_only_yields_a_book_card(tmp_path, small_limits):
    book = tmp_path / "textbook.pdf"
    make_pdf(book, pages=30, toc=[[1, "Basics", 3], [2, "Terms", 4], [1, "Advanced", 20]])

    documents = pdf_to_documents(book)

    overview, *pages = documents
    assert overview.metadata["heading"] == "Textbook overview"
    assert "Textbook: textbook" in overview.page_content
    assert "Pages: 30" in overview.page_content
    assert "Basics (p. 3)\n  Terms (p. 4)\nAdvanced (p. 20)" in overview.page_content
    assert [d.metadata["page"] for d in pages] == [1, 2]
    assert all(d.metadata["partial_index"] for d in documents)


def test_textbook_without_bookmarks_still_gets_a_card(tmp_path, small_limits):
    book = tmp_path / "plain.pdf"
    make_pdf(book, pages=30)

    overview = pdf_to_documents(book)[0]

    assert "Table of contents" not in overview.page_content
    assert "Pages: 30" in overview.page_content


def test_real_small_pdf_yields_every_page(tmp_path, small_limits):
    pdf = tmp_path / "notes.pdf"
    make_pdf(pdf, pages=8)

    documents = pdf_to_documents(pdf)

    assert [d.metadata["page"] for d in documents] == list(range(1, 9))
    assert not any("partial_index" in d.metadata for d in documents)


def test_changing_the_pdf_rules_changes_the_indexing_signature(monkeypatch):
    before = data_preparation.indexing_signature("model")

    monkeypatch.setitem(
        DATA_PREP_CONFIG,
        "pdf",
        {**DATA_PREP_CONFIG["pdf"], "book_first_pages": 7},
    )

    assert data_preparation.indexing_signature("model") != before
    assert data_preparation.indexing_signature("model").startswith("model|")


# ---------------------------------------------------------------- txt parser


def test_txt_is_read_as_utf8_or_cp1251(tmp_path):
    utf8 = tmp_path / "a.txt"
    utf8.write_text("Юридична деонтологія", encoding="utf-8")
    legacy = tmp_path / "b.txt"
    legacy.write_bytes("Юридична деонтологія".encode("cp1251"))
    empty = tmp_path / "c.txt"
    empty.write_text("  \n", encoding="utf-8")

    assert txt_to_documents(utf8)[0].page_content == "Юридична деонтологія"
    assert txt_to_documents(legacy)[0].page_content == "Юридична деонтологія"
    assert txt_to_documents(empty) == []
    assert ".txt" in data_preparation.PARSERS
    assert ".txt" in DATA_PREP_CONFIG["supported_extensions"]


# ---------------------------------------------------------- download policy

POLICY = DownloadPolicy(
    allowed_extensions=frozenset({".pdf", ".docx", ".txt"}),
    max_file_bytes=50 * MB,
    max_course_bytes=100 * MB,
)


def file(name, size_mb, deleted=False, moved=False, content_type="file"):
    return SimpleNamespace(
        content_filename=name,
        content_filesize=int(size_mb * MB),
        content_type=content_type,
        deleted=deleted,
        moved=moved,
    )


def names(files):
    return [f.content_filename for f in files]


def test_moodle_pages_are_downloaded_whatever_their_title_looks_like():
    policy = DownloadPolicy(
        allowed_extensions=frozenset({".html"}),
        max_file_bytes=50 * MB,
        max_course_bytes=100 * MB,
    )
    files = [
        file("Useful links", 0, content_type="html"),
        file("Lecture 4.1. England", 0, content_type="html"),
        file("Lecture 0 (slides)", 0, content_type="url"),
        file("clip.mp4", 5),
    ]

    assert names(select_files(policy, files)) == ["Useful links", "Lecture 4.1. England"]


def test_only_supported_extensions_are_downloaded_case_insensitively():
    files = [
        file("lecture.PDF", 1),
        file("movie.mp4", 1),
        file("song.mp3", 1),
        file("link.url", 0),
        file("README", 0),
        file("notes.txt?forcedownload=1", 1),
    ]

    assert names(select_files(POLICY, files)) == ["lecture.PDF", "notes.txt?forcedownload=1"]


def test_files_over_the_per_file_cap_are_skipped():
    files = [file("big.pdf", 51), file("ok.pdf", 50)]

    assert names(select_files(POLICY, files)) == ["ok.pdf"]


def test_course_budget_is_filled_with_the_smallest_files_first():
    files = [
        file("textbook.pdf", 45),
        file("syllabus.docx", 1),
        file("reader.pdf", 40),
        file("slides.pdf", 10),
        file("other.pdf", 30),
    ]

    # 1 + 10 + 30 + 40 = 81 fits into 100; 45 more would not. Original order is kept.
    assert names(select_files(POLICY, files)) == [
        "syllabus.docx", "reader.pdf", "slides.pdf", "other.pdf"
    ]


def test_already_downloaded_bytes_reduce_the_budget():
    files = [file("a.pdf", 30), file("b.pdf", 30)]

    assert names(select_files(POLICY, files, used_bytes=45 * MB)) == ["a.pdf"]
    assert select_files(POLICY, files, used_bytes=100 * MB) == []


def test_deleted_and_moved_entries_are_kept_and_cost_nothing():
    files = [
        file("gone.mp4", 500, deleted=True),
        file("renamed.pdf", 90, moved=True),
        file("new.pdf", 30),
    ]

    assert names(select_files(POLICY, files)) == ["gone.mp4", "renamed.pdf", "new.pdf"]


def course(course_id, *files):
    return SimpleNamespace(id=course_id, fullname=f"course {course_id}", files=list(files))


def test_budget_is_per_course_and_counts_only_supported_stored_files():
    stored = [course(1, file("old.pdf", 70), file("old.mp4", 900)), course(2)]
    changes = [
        course(1, file("a.pdf", 20), file("b.pdf", 20)),
        course(2, file("c.pdf", 50), file("d.pdf", 40)),
        course(3, file("video.mp4", 5)),
    ]

    result = apply_policy(POLICY, changes, stored)

    # Course 1 has 30 MB left, so only one 20 MB file fits; the mp4 does not count.
    assert [(c.id, names(c.files)) for c in result] == [
        (1, ["a.pdf"]),
        (2, ["c.pdf", "d.pdf"]),
    ]


def test_runner_applies_the_policy_to_what_moodle_dl_fetched():
    class FakeService:
        async def fetch_state(self, database):
            return [course(1, file("a.pdf", 1), file("clip.mp4", 1))]

    database = SimpleNamespace(get_stored_files=lambda: [])

    install_download_policy(FakeService, POLICY)
    changes = asyncio.run(FakeService().fetch_state(database))

    assert [names(c.files) for c in changes] == [["a.pdf"]]
