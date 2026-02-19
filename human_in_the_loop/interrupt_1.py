from typing import Literal,TypedDict
from langgraph.types import interrupt, Command
from langgraph.graph import StateGraph
from langgraph.constants import START, END
from langgraph.checkpoint.memory import MemorySaver

# 定义状态类型
class ApprovalState(TypedDict):
    topic: str                    #主题
    proposed_action_details: str  #提议的操作详情
    final_result: str             #最终结果

# 定义节点函数
def propose_action(state: ApprovalState) -> ApprovalState:
    """提出一个需要人类审批的操作"""
    return {
        "proposed_action_details": f"基于主题 '{state['topic']}' 的操作提议：发送营销邮件给1000个客户"
    }

def human_approval_node(state: ApprovalState) -> Command[Literal["execute_action", "revise_action"]]:
    """获取人类审批的节点"""
    # 触发中断 - 程序在此暂停
    approval_request = interrupt(
        {
            "question": "是否批准执行以下操作？",
            "action_details": state["proposed_action_details"],
            "options": ["approve", "deny"]
        }
    )
    # 恢复执行后，根据用户输入决定路由方向
    if approval_request.get("user_response") == "approve":
        return Command(goto="execute_action")
    else:
        return Command(goto="revise_action")

def execute_action(state: ApprovalState) -> ApprovalState:
    """执行已批准的操作"""
    return {
        "final_result": f"✅ 已执行操作: {state['proposed_action_details']}"
    }

def revise_action(state: ApprovalState) -> ApprovalState:
    revised_details = "发送营销邮件给50个目标客户（缩小规模）"
    result = f"❌ 操作被拒绝，已修改为: {revised_details}"
    return {
        "proposed_action_details": revised_details,
        "final_result": result
    }

# 构建需要人工审批的图
approval_graph_builder = StateGraph(ApprovalState)

# 添加节点
approval_graph_builder.add_node("propose_action", propose_action)
approval_graph_builder.add_node("human_approval", human_approval_node)
approval_graph_builder.add_node("execute_action", execute_action)
approval_graph_builder.add_node("revise_action", revise_action)

# 添加边
approval_graph_builder.add_edge(START, "propose_action")
approval_graph_builder.add_edge("propose_action", "human_approval")
approval_graph_builder.add_edge("execute_action", END)
approval_graph_builder.add_edge("revise_action", END) 

# 编译图（必须包含检查点器以支持中断）
approval_graph = approval_graph_builder.compile(checkpointer=MemorySaver())

# 启动审批流程
config = {"configurable": {"thread_id": "approval_thread_1"}}

print("=== 第一步：启动智能体，等待人工审批 ===")
try:
    result = approval_graph.invoke(
        {"topic": "产品推广活动"}, 
        config=config
    )
    print("执行完成：", result)
except Exception as e:
    print(f"智能体在等待人工审批处中断: {e}")
    
# 检查当前状态
current_state = approval_graph.get_state(config)
print(f"\n当前状态: {current_state.values}")
print(f"下一个节点: {current_state.next}")
"""
此时状态：
程序暂停在 interrupt() 处
内存中保存了当前执行状态
等待用户通过 resume 提供输入
"""

# 模拟人工拒绝审批
print("\n=== 第二步：人工拒绝审批 ===")
try:
    result = approval_graph.invoke(
        Command(resume={"user_response": "deny"}), 
        config=config
    )
    print("拒绝后的执行结果：", result)
except Exception as e:
    print(f"继续等待审批: {e}")
    
# 再次检查状态
current_state = approval_graph.get_state(config)
print(f"\n更新后状态: {current_state.values}")
print(f"下一个节点: {current_state.next}")
'''
恢复过程：
Command(resume={"user_response": "deny"}) 携带用户输入
系统从中断点继续执行
interrupt() 返回用户输入数据：{"user_response": "deny"}
执行 Command(goto="revise_action") 路由到修改节点
'''


print("\n" + "="*50)
print("=== 替代场景：直接批准工作流 ===")
print("="*50)
    
config = {"configurable": {"thread_id": "approval_thread_2"}}
    
# 初始调用
try:
    approval_graph.invoke(
        {"topic": "新产品发布"}, 
        config=config
    )
except Exception:
    pass  # 预期中的中断
# 直接批准
result = approval_graph.invoke(
    Command(resume={"user_response": "approve"}), 
    config=config
)
print("直接批准结果：", result["final_result"])
