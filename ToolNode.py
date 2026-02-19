from langchain_openai import ChatOpenAI
import os
import sys
import asyncio
from typing import TypedDict,Annotated
from langgraph.graph import StateGraph, add_messages, START, END
from langgraph.prebuilt import ToolNode,tools_condition
from langchain_core.messages import HumanMessage,AIMessage

parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
print("parent_dir", parent_dir)
sys.path.append(parent_dir)
from config.load_key import load_key

llm = ChatOpenAI(
    model="qwen3-max",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    openai_api_key=load_key('BAILIAN_API_KEY')
)

ZHIPU_API_KEY = load_key('ZHIPU_API_KEY')

from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent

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
    # tools = await mcp_client.get_tools()
    tools = []
    try:
        print("正在连接MCP服务器...")
        tools = await mcp_client.get_tools()
        print(f"成功加载 {len(tools)} 个工具")
    except Exception as e:
        print(f"警告: 无法连接到MCP服务器: {e}")
        print("将继续运行但部分功能可能受限")
        # 返回空工具列表而不是抛出异常
        tools = []

    llm_with_tools = llm.bind_tools(tools)

    async def chatnode(state: State):
        response = await llm_with_tools.ainvoke(state["messages"])
        return {'messages': [response]}
    
    builder = StateGraph(State)
    builder.add_node("chatnode",chatnode)
    tool_node = ToolNode(tools=tools)
    builder.add_node("tools",tool_node)

    builder.add_edge(START, 'chatnode')
    builder.add_conditional_edges(
        "chatnode",
        tools_condition
    )
    builder.add_edge('tools','chatnode')

    graph = builder.compile()
    '''
    1.用户输入
    2.chatnode处理
      LLM分析用户意图
      决定调用哪个工具
      返回包含工具调用的AIMessage
    3.条件判断
      tools_condition逻辑：
      如果消息包含工具调用 → 跳转到"tools"节点
      如果消息是普通回复 → 跳转到END
    4.ToolNode执行
      提取工具调用信息
      调用对应的MCP工具
      返回工具执行结果
    5.循环处理
      将工具结果返回给chatnode，LLM可以：
      直接返回结果给用户
      或者基于结果进行进一步工具调用
    '''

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

    



