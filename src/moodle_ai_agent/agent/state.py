from langgraph.graph import MessagesState

from moodle_ai_agent.agent.retriever import RetrievedChunk


class AgentState(MessagesState):
    # Whose course materials to search. Retrieval is skipped when missing.
    user_id: int | None
    # None means retrieval was not attempted.
    retrieved: list[RetrievedChunk] | None
    retrieval_failed: bool
    # Compact text tree of the user's courses and sections.
    outline: str | None
    # Whole documents the student named in the question (see agent/documents.py).
    documents: list | None
    # The student's deadlines and recent Moodle updates (see agent/timeline_context.py).
    timeline: str | None