import time
from typing import TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.constants import START,END
from langgraph.graph import StateGraph

class State(TypedDict):
    number:int
    user_id:str

class ConfigSchema(TypedDict):
    user_id:str

def node_1(state:State,config:RunnableConfig):
    user_id = config["configurable"]["user_id"]
    return {"number":state["number"]+1,"user_id":user_id}

builder = StateGraph(State, context_schema=ConfigSchema)
builder.add_node("node1", node_1)
builder.add_edge(START,"node1")
builder.add_edge("node1",END)

graph = builder.compile()
print(graph.invoke({"number":5},config={"configurable":{"user_id":"123"}}))