import asyncio
from langgraph.prebuilt import create_react_agent
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_core.messages import HumanMessage
import os
import sys
from langchain_openai import ChatOpenAI

parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
print("parent_dir", parent_dir)
sys.path.append(parent_dir)
from config.load_key import load_key

llm = ChatOpenAI(
    model="qwen3-max",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    openai_api_key=load_key('BAILIAN_API_KEY')
)

fastmcp_server_config = {
    'url':'http://127.0.0.1:8090/sse',
    'transport':'sse'
}

#MCP客户端
mcp_client = MultiServerMCPClient(
    {
        'fast_mcp':fastmcp_server_config,
    }
)
async def create_agent():
    mcp_tools = await mcp_client.get_tools()

    weather_tool = mcp_tools[0]
    print('weather_tool',weather_tool)
    result = await weather_tool.ainvoke({"query": "北京今天天气怎么样"})
    print("工具调用结果:", result)
 
    response = llm.invoke(f"请将以下天气信息转换为友好的中文回复：{result}")
    print("\n最终回复:", response.content)

    return response.content

if __name__ == '__main__':
    result = asyncio.run(create_agent())
    