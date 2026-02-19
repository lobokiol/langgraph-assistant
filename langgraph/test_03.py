from typing import TypedDict

from langgraph.constants import END,START
from langgraph.graph import StateGraph

class InputState(TypedDict):
    user_input:str

class OutputState(TypedDict):
    graph_output:str

class OverallState(TypedDict):
    user_input:str
    foo:str
    bar:str
    graph_output:str

    
class PrivateState(TypedDict):
    bar:str

def node_1(state:InputState) -> OverallState:
    return {"foo": state["user_input"] + ">2"}

def node_2(state:OverallState) -> PrivateState:
    return {"bar": state["foo"] + ">3"}

def node_3(state:PrivateState) -> OutputState:
    return {"graph_output":state["bar"] + ">4"}

#构建图
#builder = StateGraph(OverallState,input=InputState,output=OverallState)
builder = StateGraph(OverallState,input_schema=InputState,output_schema=OverallState)
#添加Node
builder.add_node("node_1",node_1)
builder.add_node("node_2",node_2)
builder.add_node("node_3",node_3)
#添加Edge
builder.add_edge(START,"node_1")
builder.add_edge("node_1","node_2")
builder.add_edge("node_2","node_3")
builder.add_edge("node_3",END)
#编译图
graph = builder.compile()
#调用图
print(graph.invoke({"user_input":"1"}))

try:
    # 尝试使用Graphviz
    from IPython.display import Image, display
    display(Image(graph.get_graph().draw_png()))
    print("使用Graphviz渲染成功！")
except Exception as e:
    print(f"Graphviz不可用: {e}")
    # 回退到文本显示
    print("图形结构:")
    print(graph.get_graph().draw_ascii())