from langgraph.checkpoint.memory import InMemorySaver
from langgraph.prebuilt import create_react_agent
import os
import sys
from langchain_openai import ChatOpenAI
from langchain_mcp_adapters.client import MultiServerMCPClient
import asyncio

parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
print("parent_dir", parent_dir)
sys.path.append(parent_dir)

from config.load_key import load_key

# 在异步函数内部创建MCP客户端
fastmcp_server_config = {
    'url': 'http://127.0.0.1:8090/sse',
    'transport': 'sse'
}

# 创建MCP客户端并确保正确连接
mcp_client = MultiServerMCPClient({
    'fast_mcp': fastmcp_server_config,
}) 
    
# 获取可用工具
tools = asyncio.run(mcp_client.get_tools())
print('可用工具:', [tool.name for tool in tools])

# 初始化LLM
llm = ChatOpenAI(
    model="qwen3-max",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    openai_api_key=load_key('BAILIAN_API_KEY')
)

# 创建检查点存储
checkpointer = InMemorySaver()

# 创建代理
agent = create_react_agent(
    llm,
    tools=tools,
    prompt="你是一个生活场景助手，请根据用户的输入，返回结果。",
    checkpointer=checkpointer
)

config1 = {
    "configurable": {
        "thread_id": "1"
    }
}

config2 = {
    "configurable": {
        "thread_id": "2"
    }
}

# 第一次查询
print("=== 第一次查询 ===")
resp1 = asyncio.run(agent.ainvoke(
    {"messages": [{"role": "user", "content": "北京的天气怎么样？"}]},
    config1
))
print("响应:", resp1['messages'][-1].content)
    

# 第二次查询（测试短期记忆）
print("\n=== 第二次查询 ===")

resp2 = asyncio.run(agent.ainvoke(
    {"messages": [{"role": "user", "content": "那上海呢？"}]},
    config1
))
print("响应:", resp2['messages'][-1].content)

