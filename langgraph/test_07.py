from langgraph.graph import StateGraph
from langgraph.graph.message import add_messages
from langgraph.constants import START,END
from typing import TypedDict

class State(TypedDict):
    messages:str


# 定义处理节点
def node_1(State):
    """提供天气信息"""
    return {"messages":"今天天气不错！"}

def node_2(State):
    """销售处理节点"""
    return {"messages": "帮您查询到具体的车票信息"}

# 定义路由函数 - 根据最新消息内容决定路由方向
def router(State):
    """根据消息内容动态决定路由目标"""
    content = State["messages"]
    
    if "天气" in content:
        return "node_1" 
    elif "车票" in content:
        return "node_2"  
    else:
        return END  # 没有匹配的关键词，结束流程

# 创建状态图
builder = StateGraph(State)

# 添加节点
builder.add_node("node_1", node_1)
builder.add_node("node_2", node_2)

# 设置路由
builder.add_conditional_edges(
    START,  # 从输入节点开始
    router,   # 路由函数
    {
        "node_1": "node_1",  # 如果路由函数返回"node_1"，则到node_1节点
        "node_2": "node_2",      # 如果路由函数返回"node_2"，则到node_2节点
        END: END               # 如果路由函数返回END，则结束
    }
)

# 编译工作流
graph = builder.compile()

# 测试不同的输入
result = graph.invoke({
    "messages":"今天天气怎么样"
    })
print(result)

result = graph.invoke({
    "messages": "查询明天北京到上海的车票信息"
})
print(result)

result = graph.invoke({
    "messages": "你是谁？"
})
print(result)
print("流程已结束，没有处理节点被调用")
