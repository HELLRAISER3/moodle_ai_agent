from langchain_openrouter import ChatOpenRouter
from langgraph.graph import StateGraph, START, END

from moodle_ai_agent.agent.retriever import Retriever
from moodle_ai_agent.agent.state import AgentState
from moodle_ai_agent.agent.nodes import create_nodes
from moodle_ai_agent.enviroment_config import OPENROUTER_API_KEY, OPENROUTER_MODEL


def build_agent(retriever: Retriever | None = None, model=None, course_outline=None, document_finder=None, timeline_context=None):
    """Build the RAG agent: retrieve course excerpts, then answer.

    Without a retriever the agent answers without course materials.
    `course_outline` adds the structure of the student's courses to the prompt.
    `timeline_context` adds the student's deadlines and recent Moodle updates.
    `model` is only injected in tests; by default OpenRouter is used.
    """

    if model is None:
        if not OPENROUTER_API_KEY or not OPENROUTER_MODEL:
            raise RuntimeError(
                "OPENROUTER_API_KEY and OPENROUTER_MODEL must be set "
                "in the environment or .env file."
            )

        model = ChatOpenRouter(
            api_key=OPENROUTER_API_KEY,
            model=OPENROUTER_MODEL,
            temperature=0.3,
        )

    nodes = create_nodes(model, retriever, course_outline, document_finder, timeline_context)

    builder = StateGraph(AgentState)

    builder.add_node("retrieve", nodes["retrieve"])
    builder.add_node("call_model", nodes["call_model"])

    builder.add_edge(START, "retrieve")
    builder.add_edge("retrieve", "call_model")
    builder.add_edge("call_model", END)

    return builder.compile()