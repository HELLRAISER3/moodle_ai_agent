import pytest
from langchain_core.documents import Document
from langchain_core.messages import AIMessage, SystemMessage
from qdrant_client import QdrantClient

from moodle_ai_agent.agent.documents import AttachedDocument, DocumentFinder
from moodle_ai_agent.agent.graph import build_agent
from moodle_ai_agent.agent.prompts import build_system_prompt
from moodle_ai_agent.agent.retriever import RetrievedChunk, Source
from moodle_ai_agent.data_preparation.qdrant_store import QdrantStore


def make_tree(tmp_path, *relative_paths):
    for relative in relative_paths:
        path = tmp_path / "1" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")


def names(finder, query):
    return [label.rsplit("/", 1)[-1] for _, label in finder.matches(1, query)]


@pytest.fixture
def finder(tmp_path):
    return DocumentFinder(QdrantClient(":memory:"), data_root=tmp_path)


def test_the_document_named_in_the_question_is_found_by_its_title(tmp_path, finder):
    make_tree(
        tmp_path,
        "English/Module 2/Law What is it.docx",
        "English/Module 2/What is law.docx",
        "English/Module 2/Company law.docx",
        "English/Module 2/Contracts.docx",
    )

    found = names(finder, "Зроби будь ласка завдання до самостійної роботи law what is it")

    # The exact title comes first; a one-word overlap ("law") is not enough to attach a file.
    assert found == ["Law What is it.docx", "What is law.docx"]


def test_wording_that_only_describes_the_request_matches_nothing(tmp_path, finder):
    make_tree(
        tmp_path,
        "English/Module 2/Завдання для самостійної роботи.html",
        "English/Module 3/U 16 Завдання до практичних.docx",
    )

    assert names(finder, "зроби завдання до самостійної та практичних занять") == []


def test_a_number_alone_is_not_evidence(tmp_path, finder):
    make_tree(tmp_path, "English/Module 2/U 2 Company law.docx")

    assert names(finder, "what does the law say in module 2") == []


def test_numbered_titles_do_not_mix_up(tmp_path, finder):
    make_tree(tmp_path, "Law/Тема 2.docx", "Law/Тема 12.docx")

    assert names(finder, "розкажи про тема 2") == ["Тема 2.docx"]


def test_word_endings_do_not_prevent_a_match(tmp_path, finder):
    make_tree(tmp_path, "Theory/Правові системи сучасності.docx")

    assert names(finder, "що написано про правові системи") == ["Правові системи сучасності.docx"]


def test_the_course_named_in_the_question_breaks_ties(tmp_path, finder):
    make_tree(tmp_path, "Право/Модуль/Лекція 1.docx", "Логіка/Модуль/Лекція 1.docx")

    found = finder.matches(1, "перекажи лекція 1 з логіки")

    assert [label.split("/")[0] for _, label in found] == ["Логіка", "Право"]


def test_earlier_messages_are_only_used_when_the_latest_names_nothing(tmp_path, finder):
    make_tree(tmp_path, "English/Module 2/Law What is it.docx")

    assert [d.label for d in finder.find(1, "make five more questions", "law what is it")] == []
    # (no indexed text in this empty store, so nothing is loaded either way)
    assert finder.matches(1, "make five more questions") == []
    assert finder.matches(1, "law what is it") != []


def chunk(path, index, text):
    return Document(page_content=text, metadata={"source": str(path), "chunk_index": index})


def test_file_text_is_read_in_order_and_cut_at_the_limit(tmp_path):
    client = QdrantClient(":memory:")
    store = QdrantStore(client, "1")
    path = tmp_path / "doc.docx"
    other = tmp_path / "other.docx"
    # Stored out of order, and next to another file's chunks.
    store.add_chunks(
        [chunk(path, 2, "third"), chunk(path, 0, "first"), chunk(other, 0, "unrelated"), chunk(path, 1, "second")],
        [[0.1] * QdrantStore.VECTOR_SIZE] * 4,
    )

    assert store.file_text(str(path), 1000) == ("first\n\nsecond\n\nthird", False)

    text, truncated = store.file_text(str(path), 9)
    assert truncated and text.startswith("first") and "second" not in text
    assert store.file_text(str(tmp_path / "missing.docx"), 100) == ("", False)


def test_finder_loads_the_whole_named_document_within_its_budget(tmp_path):
    client = QdrantClient(":memory:")
    store = QdrantStore(client, "1")
    make_tree(tmp_path, "English/Module 2/Law What is it.docx", "English/Module 2/Legal Systems.docx")
    root = (tmp_path / "1" / "English" / "Module 2").resolve()
    for title, words in (("Law What is it", "alpha"), ("Legal Systems", "beta")):
        path = root / f"{title}.docx"
        store.add_chunks(
            [chunk(path, i, f"{words}{i} " * 50) for i in range(3)],
            [[0.1] * QdrantStore.VECTOR_SIZE] * 3,
        )

    small = DocumentFinder(client, data_root=tmp_path, max_chars=1500, per_document_chars=900)
    documents = small.find(1, "explain law what is it and legal systems")

    assert [d.label.rsplit("/", 1)[-1] for d in documents] == ["Law What is it.docx", "Legal Systems.docx"]
    assert documents[0].truncated and documents[0].text.startswith("alpha0")
    assert documents[1].truncated and sum(len(d.text) for d in documents) <= 1500


def test_prompt_attaches_documents_and_does_not_repeat_their_excerpts():
    document = AttachedDocument(label="Eng/Law.docx", text="FULL TEXT OF THE LAW DOCUMENT", truncated=False)
    chunks = [
        RetrievedChunk("duplicate excerpt", Source("Eng/Law.docx", "", 0.7)),
        RetrievedChunk("other excerpt", Source("Eng/Other.pdf", "", 0.6)),
    ]

    prompt = build_system_prompt(chunks, documents=[document])

    assert "Attached documents (the student named these)" in prompt and "### Eng/Law.docx\nFULL TEXT OF THE LAW DOCUMENT" in prompt
    assert "duplicate excerpt" not in prompt and "other excerpt" in prompt
    assert "Attached documents (the student named these)" not in build_system_prompt(chunks)


@pytest.mark.asyncio
async def test_agent_gives_the_model_the_document_the_student_named():
    class FakeFinder:
        def __init__(self):
            self.queries = None

        async def afind(self, user_id, *queries):
            self.queries = queries
            return [AttachedDocument("Eng/Law.docx", "REAL DOCUMENT BODY", False)]

    class Model:
        def __init__(self):
            self.system = None

        async def ainvoke(self, messages):
            self.system = next(m.content for m in messages if isinstance(m, SystemMessage))
            return AIMessage(content="ok")

    finder, model = FakeFinder(), Model()
    agent = build_agent(model=model, document_finder=finder)

    from langchain_core.messages import HumanMessage

    result = await agent.ainvoke({
        "messages": [HumanMessage(content="first"), HumanMessage(content="second"), HumanMessage(content="law what is it")],
        "user_id": 1,
    })

    assert "REAL DOCUMENT BODY" in model.system
    assert finder.queries == ("law what is it", "first second")
    assert [d.label for d in result["documents"]] == ["Eng/Law.docx"]


def test_timeline_reaches_the_model_prompt():
    prompt = build_system_prompt(None, timeline="Deadlines. Now: 2026-12-12\n- КАЗУСИ (Law, assign)")

    assert "Deadlines. Now: 2026-12-12" in prompt
    assert "Never say you cannot see the student's deadlines" in prompt
