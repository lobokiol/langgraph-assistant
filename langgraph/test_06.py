from typing import TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.constants import START,END
from langgraph.graph import StateGraph

class State(TypedDict):
    number: int

def node_1(state:State):
    return {"number":state["number"]+1}

builder = StateGraph(State)
builder.add_node("node_1",node_1)

def routing_func(state:State) -> str:
    if state["number"] > 5:
        return True
    else:
        return False

builder.add_conditional_edges(START, routing_func, {True: "node_1", False: END})
builder.add_edge("node_1", END)

graph = builder.compile()
print(graph.invoke({"number":3}))
print(graph.get_graph().draw_ascii())