from typing import TypedDict, List, Annotated
from operator import add
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Command
from langgraph.checkpoint.memory import MemorySaver
from langchain_core.messages import HumanMessage, AIMessage, AnyMessage

# 定义状态类
class EditorState(TypedDict):
    content: str
    messages: List[AnyMessage]

def create_content_node(state: EditorState):
    """创建初始内容的节点"""
    initial_content = "这是AI生成的初始内容，需要人工审核和编辑。"
    return {
        "content": initial_content,
        "messages": [AIMessage(content="已生成初始内容")]
    }

def human_edit_node(state: EditorState):
    """人工编辑节点 - 使用 interrupt 等待人工输入"""
    current_content = state["content"]
    
    # 中断执行，等待人工编辑
    edited_content = interrupt({
        "message": "请编辑以下内容：",
        "current_content": current_content
    })
    
    # 使用人工编辑的值更新状态
    return {
        "content": edited_content,
        "messages": [AIMessage(content="内容已完成人工编辑")]
    }

# 构建图
builder = StateGraph(EditorState)

# 添加节点
builder.add_node("create", create_content_node)
builder.add_node("edit", human_edit_node)

# 设置执行流程
builder.add_edge(START, "create")
builder.add_edge("create", "edit")
builder.add_edge("edit", END)

# 编译图
graph = builder.compile(checkpointer=MemorySaver())

# 运行示例
if __name__ == "__main__":
    config = {"configurable": {"thread_id": "edit_example"}}
    
    print("=== 第一步：生成初始内容 ===")
    try:
        # 执行到人工编辑节点会中断
        graph.invoke({
            "content": "",
            "messages": [HumanMessage(content="请创建内容")]
        }, config=config)
    except Exception as e:
        print(f"✅ 在人工编辑节点中断: {type(e).__name__}")
    
    # 检查状态
    current_state = graph.get_state(config)
    print(f"\n当前状态: {current_state.values}")
    print(f"下一个节点: {current_state.next}")
    
    print("\n=== 第二步：人工编辑内容 ===")
    # 模拟人工编辑
    user_edited_content = "这是经过人工编辑和改进后的内容，质量更高！"
    print(f"人工编辑为: {user_edited_content}")
    
    print("\n=== 第三步：恢复执行 ===")
    # 使用人工编辑的值恢复执行
    result = graph.invoke(
        Command(resume=user_edited_content),
        config=config
    )
    current_state = graph.get_state(config)
    print(f"\n更新后状态: {current_state.values}")
    print(f"下一个节点: {current_state.next}")