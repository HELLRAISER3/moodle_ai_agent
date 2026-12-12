import pytest
from langchain_core.documents import Document
from qdrant_client import QdrantClient

from moodle_ai_agent.agent.course_outline import CourseOutline, build_outline
from moodle_ai_agent.agent.prompts import build_system_prompt
from moodle_ai_agent.application.application import Application
from moodle_ai_agent.data_preparation import data_preparation
from moodle_ai_agent.data_preparation import (
    file_processing_jobs_database as jobs_db,
)
from moodle_ai_agent.data_preparation.qdrant_store import QdrantStore
from moodle_ai_agent.moodle.config.config import DATA_INGEST_CONFIG
from moodle_ai_agent.utils.names import clean_moodle_name


def touch(root, *parts):
    path = root.joinpath(*parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x", encoding="utf-8")

    return path


@pytest.fixture
def student_dir(tmp_path):
    user = tmp_path / "1"
    touch(user, "Law", "Module 2", "Lecture 2.docx")
    touch(user, "Law", "Module 10", "Lecture 10.docx")
    touch(user, "Law", "Module 2", "Quiz", "Quiz.html")
    touch(user, "Law", "Module 2", "Lecture 2.pdf")  # same title as the docx
    touch(user, "Law", "Syllabus.pdf")
    touch(user, "Law", "Module 2", "video.mp4")  # not indexable: not listed
    touch(user, "Logic", "Intro", "Slides.pptx")
    touch(user, "stray.pdf")  # directly in the user dir: no course
    return user


def test_outline_lists_courses_sections_and_titles_in_natural_order(student_dir):
    outline = build_outline(student_dir)

    assert outline == "\n".join(
        [
            "Law (4 files)",
            "  - (course root): Syllabus",
            "  - Module 2: Lecture 2; Quiz",
            "  - Module 10: Lecture 10",
            "Logic (1 files)",
            "  - Intro: Slides",
        ]
    )


def test_outline_falls_back_to_less_detail_when_too_long(student_dir):
    sections_only = build_outline(student_dir, max_chars=110)
    courses_only = build_outline(student_dir, max_chars=40)

    assert "Lecture 2" not in sections_only
    assert "  - Module 2 (2)" in sections_only
    assert courses_only == "Law (4 files)\nLogic (1 files)"


def test_the_course_a_question_is_about_gets_every_file_title(tmp_path):
    user = tmp_path / "1"
    for number in range(40):
        touch(user, "Історія держави і права", f"Тема {number}", f"Лекція {number}.pdf")
        touch(user, "Теорія держави і права", f"Тема {number}", f"Тест {number}.pdf")
        touch(user, "Логіка", f"Тема {number}", f"Вправи {number}.docx")

    asked = build_outline(user, max_chars=6000, query="структура курсу історії держави і права")

    # Only the best match (history) is spelled out; "theory" shares words but fewer.
    assert "Лекція 39" in asked
    assert "Тест 39" not in asked and "Вправи 39" not in asked
    assert "Теорія держави і права (40 files)\n  - Тема 0 (1)" in asked
    # Without a recognisable course the whole tree is summarised by sections.
    unspecific = build_outline(user, max_chars=2400, query="tell me the structure")
    assert "Лекція 39" not in unspecific and "Тема 39 (1)" in unspecific


def test_outline_is_empty_without_materials(tmp_path):
    assert build_outline(tmp_path / "nobody") == ""
    assert CourseOutline(data_root=tmp_path).for_user(7) == ""


def test_moodle_markup_in_names_is_removed(tmp_path):
    user = tmp_path / "1"
    touch(user, "Law", "＜span class=＂mod＂＞Debtors＜⧸span＞", "KU 242.pdf")

    assert "Debtors" in build_outline(user)
    assert "span" not in build_outline(user)
    assert clean_moodle_name("＜b＞Hi＜⧸b＞") == "Hi"


def test_prompt_includes_the_outline_only_when_there_is_one():
    with_outline = build_system_prompt([], outline="Law (1 files)")
    without = build_system_prompt([], outline=None)

    assert "The student's courses and their structure:\nLaw (1 files)" in with_outline
    assert "courses and their structure" not in without


def test_context_header_names_course_section_and_title(tmp_path, monkeypatch):
    root = tmp_path / "data"
    monkeypatch.setitem(DATA_INGEST_CONFIG["moodle"], "download_dir", str(root))
    page = touch(root, "1", "Law", "Module 2", "Grading", "Grading.html")
    outside = tmp_path / "elsewhere" / "notes.pdf"

    assert data_preparation.context_header(page, 1) == "Law / Module 2 / Grading"
    assert data_preparation.context_header(outside, 1) == "notes"


@pytest.fixture
def jobs(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs_db, "DB_PATH", tmp_path / "jobs.db")
    jobs_db.init_db()

    return tmp_path


def register(path, user_id="1"):
    stat = path.stat()

    return jobs_db.register_file_job(user_id, str(path), stat.st_size, stat.st_mtime_ns)


def test_startup_forgets_files_deleted_while_the_app_was_down(jobs):
    kept = touch(jobs, "data", "1", "kept.html")
    gone = touch(jobs, "data", "1", "gone.html")
    kept_job, gone_job = register(kept), register(gone)

    client = QdrantClient(":memory:")
    store = QdrantStore(client, "1")

    def index(path):
        chunk = Document(page_content="text", metadata={"source": str(path), "chunk_index": 0})
        store.replace_file_chunks(str(path), [chunk], [[0.1] * QdrantStore.VECTOR_SIZE])

    index(kept)
    index(gone)
    gone.unlink()

    app = Application()
    app.qdrant_client = client
    app._prune_missing_files()

    assert jobs_db.get_job(kept_job) is not None
    assert jobs_db.get_job(gone_job) is None
    sources = {
        point.payload["source"]
        for point in client.scroll(store.collection_name, limit=10, with_payload=True)[0]
    }
    assert sources == {str(kept)}
