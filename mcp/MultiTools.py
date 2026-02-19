from langchain_openai import ChatOpenAI
import os
import sys
import asyncio
from typing import TypedDict, Annotated
from langgraph.graph import StateGraph, add_messages, START, END
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage

parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
print("parent_dir", parent_dir)
sys.path.append(parent_dir)
from config.load_key import load_key

#手动处理工具调用逻辑

llm = ChatOpenAI(
    model="qwen3-max",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    openai_api_key=load_key('BAILIAN_API_KEY')
)

ZHIPU_API_KEY = load_key('ZHIPU_API_KEY')

from langchain_mcp_adapters.client import MultiServerMCPClient
'''
MultiServerMCPClient 作为一个客户端类,可以同时连接和管理多个 MCP 服务器,并将它们提供的工具统一暴露给LangGraph应用。
'''

# 配置多个MCP服务器的连接信息
amap_maps_mcp_server_config = {
    "transport": "sse",
    "url": "https://mcp.api-inference.modelscope.net/56d60af70e774d/sse"
}

my12306_mcp_server_config = {
    "args": [
        "-y",
        "12306-mcp"
    ],
    "command": "npx",
    "transport": "stdio"
}

web_search_mcp_server_config = {
    "url": f"https://open.bigmodel.cn/api/mcp/web_search/sse?Authorization={ZHIPU_API_KEY}",
    "transport": "sse"
}
# 创建多服务器MCP客户端实例
mcp_client = MultiServerMCPClient(
    {
        'amap_maps_mcp_server_config': amap_maps_mcp_server_config,
        'my12306_mcp_server_config': my12306_mcp_server_config,
        'web_search_mcp_server_config': web_search_mcp_server_config
    }
)

class State(TypedDict):
    messages: Annotated[list, add_messages]

async def create_graph():
    tools = await mcp_client.get_tools()
    tool_map = {tool.name: tool for tool in tools}

    llm_with_tools = llm.bind_tools(tools)

    async def chatnode(state: State):
        response = await llm_with_tools.ainvoke(state["messages"])
        return {'messages': [response]}
    
    async def tools_node(state: State):
        last_message = state["messages"][-1]
        
        tool_calls = last_message.tool_calls
        if not tool_calls:
            return {'messages': [AIMessage(content="没有找到工具调用信息")]}
        
        results = []
        for tool_call in tool_calls:
            tool_name = tool_call['name']
            tool_args = tool_call['args']
            
            if tool_name in tool_map:
                try:
                    # 执行工具调用
                    tool_result = await tool_map[tool_name].ainvoke(tool_args)
                    results.append(ToolMessage(
                        content=str(tool_result),
                        tool_call_id=tool_call['id']
                    ))
                except Exception as e:
                    results.append(ToolMessage(
                        content=f"工具调用失败: {str(e)}",
                        tool_call_id=tool_call['id']
                    ))
            else:
                results.append(ToolMessage(
                    content=f"未知工具: {tool_name}",
                    tool_call_id=tool_call['id']
                ))
        
        return {'messages': results}
    
    def should_continue(state: State):
        last_message = state["messages"][-1]
        
        # 如果上一条消息包含工具调用，则执行工具节点
        if hasattr(last_message, 'tool_calls') and last_message.tool_calls:
            return "tools"
        # 否则结束对话
        return END

    builder = StateGraph(State)
    builder.add_node("chatnode", chatnode)
    builder.add_node("tools", tools_node)

    builder.add_edge(START, 'chatnode')
    builder.add_conditional_edges(
        "chatnode",
        should_continue
    )
   
    '''
    add_conditional_edges 的作用：
    1. 在chatnode节点执行完成后,不会直接跳到下一个固定节点
    2. 而是调用should_continue函数,根据当前状态动态决定下一步
    3. should_continue返回:
       - "tools": 如果LLM决定调用工具,则跳转到tools节点
       - "END": 如果LLM直接回复用户,则结束整个流程
    
    参数：
    source_node: 条件边的起始节点（这里是"chatnode"）
    condition: 条件判断函数,接收state参数,返回下一个节点的名称或END
    
    这种设计实现了ReAct模式的循环:
    用户输入 → LLM思考 → 决定调用工具 → 执行工具 → 结果返回LLM → LLM再次思考 → 最终回复用户
    '''

    builder.add_edge('tools', 'chatnode')

    graph = builder.compile()
    
    return graph

async def main():
    graph = await create_graph()
    response = await graph.ainvoke({
        "messages": [
            HumanMessage(content="搜索今天贵州茅台股票信息")
        ]
    })
    print(response)

    print("**************************************************************************")

    response = await graph.ainvoke({
        "messages": [
            HumanMessage(content="查询北京到上海的高铁票")
        ]
    })
    print(response)

if __name__ == '__main__':
    asyncio.run(main())