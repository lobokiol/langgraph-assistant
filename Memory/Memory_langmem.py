from langgraph.prebuilt import create_react_agent
from langgraph.store.memory import InMemoryStore
import os
import sys
from langmem import create_manage_memory_tool,create_search_memory_tool
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, AIMessage

parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(parent_dir)
from config.load_key import load_key

# 初始化LLM
llm = ChatOpenAI(
    model="qwen3-max",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    openai_api_key=load_key('BAILIAN_API_KEY')
)

agent = create_react_agent(
    model=llm,
    tools=[
           create_manage_memory_tool(namespace=("memories",)),#用于创建、更新、删除记忆的工具
           create_search_memory_tool(namespace=("memories",)) #用于搜索现有记忆的工具
          ],
    store=InMemoryStore()
)
response = agent.invoke({"messages":[HumanMessage(content="请记住我喜欢苹果")]})
print('response',response["messages"][-1].content)

search_result = agent.invoke({"messages":[HumanMessage(content="你知道我喜欢什么吗？")]})
print('response',response["messages"][-1].content)
