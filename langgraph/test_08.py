from typing import TypedDict, Annotated
from operator import add
from langgraph.graph import StateGraph, add_messages, START, END
from langchain_core.messages import HumanMessage, AIMessage
import time
from langgraph.config import get_stream_writer
# 定义状态
class CounterState(TypedDict):
    messages: Annotated[list, add_messages]  # 消息列表（自动累加）
    counter: int                             # 计数器（直接覆盖）
    history: Annotated[list[str], add]       # 历史记录（自动累加）

# 节点函数
def node_a(state: CounterState):
    """节点A：处理用户输入"""
    print("🔹 执行节点A...")
    writer = get_stream_writer()
    writer({"node":">>> node_a"})
    time.sleep(1)
    
    return {
        "messages": [AIMessage(content=f"节点A回复: 当前计数 {state['counter']}")],
        "counter": state["counter"] + 1,
        "history": ["经过节点A"]
    }

def node_b(state: CounterState):
    """节点B：继续处理"""
    print("🔹 执行节点B...")
    writer = get_stream_writer()
    writer({"node":">>> node_b"})
    time.sleep(1)
    return {
        "messages": [AIMessage(content=f"节点B回复: 更新计数 {state['counter']}")],
        "counter": state["counter"] * 2,
        "history": ["经过节点B"]
    }

def node_c(state: CounterState):
    """节点C：最终处理"""
    print("🔹 执行节点C...")
    writer = get_stream_writer()
    writer({"node":">>> node_c"})
    time.sleep(1)
    
    return {
        "messages": [AIMessage(content=f"最终结果: {state['counter']}")],
        "counter": state["counter"] + 100,
        "history": ["经过节点C", "处理完成"]
    }

# 构建图

builder = StateGraph(CounterState)
    
builder.add_node("node_a", node_a)
builder.add_node("node_b", node_b) 
builder.add_node("node_c", node_c)
    
builder.add_edge(START, "node_a")
builder.add_edge("node_a", "node_b")
builder.add_edge("node_b", "node_c")
builder.add_edge("node_c", END)
    
graph = builder.compile()


# 初始状态
initial_state = {
    "messages": [HumanMessage(content="开始计数")],
    "counter": 10,
    "history": ["初始状态"]
}
    
print("=== 初始状态 ===")
print(f"{initial_state}\n")
    
# 1. values 模式
print("  1. stream_mode='values'")
print("   - 返回每个节点的完整状态快照")
print("   - 包含所有累积结果")
print("   - 输出:")
    
for i, chunk in enumerate(graph.stream(initial_state, stream_mode="values")):
    print(f"     步骤 {i+1}: {chunk}")
print()
    
# 2. updates 模式  
print("  2. stream_mode='updates'")
print("   - 只返回状态变化的部分")
print("   - 性能最佳，数据量最小")
print("   - 输出:")
    
for i, chunk in enumerate(graph.stream(initial_state, stream_mode="updates")):
    print(f"     步骤 {i+1}: {chunk}")
print()
    
# 3. messages 模式
print("  3. stream_mode='messages'")
print("   - 以消息对象格式输出")
print("   - 包含节点名称、类型等信息")
print("   - 输出:")
    
for i, chunk in enumerate(graph.stream(initial_state, stream_mode="messages")):
    print(f"     步骤 {i+1}: {chunk}")
print()


# 4. custom 模式
print("  5. stream_mode='custom'")
print("   - 自定义输出格式")
print("   - 适用于特殊输出场景")
print("   - 输出:")
    
for i, chunk in enumerate(graph.stream(initial_state, stream_mode="custom")):
    print(f"     步骤 {i+1}: {chunk}")
print()