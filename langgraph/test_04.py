from langchain_core.messages import AnyMessage,AIMessage,HumanMessage
from langgraph.graph import StateGraph
from langgraph.graph.message import add_messages
from typing import Annotated,TypedDict
from operator import add

class State(TypedDict):
    messages:Annotated[list[AnyMessage],add_messages]
    list_field:Annotated[list[int],add]
    extra_field:int

def node1(state:State):
    new_message = AIMessage("1")
    return {"messages":[new_message],"list_field":[10],"extra_field":10}

def node2(state:State):
    new_message = AIMessage("2")
    return {"messages":[new_message],"list_field":[20],"extra_field":20}

graph = (
         StateGraph(State)
         .add_node("node1",node1)
         .add_node("node2",node2)
         .set_entry_point("node1")
         .add_edge("node1","node2")
         .compile()
         )

result = graph.invoke({"messages":[HumanMessage("0")],"list_field":[1,2,3],"extra_field":0})
print(result)