from langchain_openai import ChatOpenAI
import os
import sys
import asyncio

parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
print("parent_dir", parent_dir)
sys.path.append(parent_dir)
from config.load_key import load_key

llm = ChatOpenAI(
    model="qwen3-max",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    openai_api_key=load_key('BAILIAN_API_KEY')
)

from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent

async def main():
    client = MultiServerMCPClient(
        {
            "12306-mcp": {
                "args": [
                "-y",
                "12306-mcp"
                ],
            "command": "npx",
            "transport": "stdio"
            }
        }
    )
    
    tools = await client.get_tools()
    agent = create_react_agent(
        model=llm,
        tools=tools
    )
    
    response = await agent.ainvoke(
        {"messages": [{"role": "user", "content": "查询下明天北京到上海的高铁票"}]}
    )
    print(response)
    print("******************************************************************")
    print(response["messages"][-1].content)

# 运行主函数
if __name__ == "__main__":
    asyncio.run(main())