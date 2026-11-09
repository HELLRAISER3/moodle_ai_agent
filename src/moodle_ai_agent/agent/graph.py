import os

from langchain_openrouter import ChatOpenRouter
from langgraph.graph import StateGraph, START, END

from moodle_ai_agent.agent.state import AgentState
from moodle_ai_agent.agent.nodes import create_nodes
from moodle_ai_agent.enviroment_config import OPENROUTER_API_KEY, OPENROUTER_MODEL

def build_agent():

    model = ChatOpenRouter(
        api_key=OPENROUTER_API_KEY,
        model=OPENROUTER_MODEL,
        temperature=0.3,
    )

    nodes = create_nodes(model)

    builder = StateGraph(AgentState)

    builder.add_node("call_model", nodes["call_model"])

    builder.add_edge(START, "call_model")
    builder.add_edge("call_model", END)

    return builder.compile()