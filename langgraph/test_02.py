import datetime
from langchain.tools import tool
import os

import sys
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(parent_dir)
from config.load_key import load_key

if not os.environ.get("BAILIAN_API_KEY"):
    os.environ["BAILIAN_API_KEY"] = load_key("BAILIAN_API_KEY")

from langchain_openai import ChatOpenAI
llm = ChatOpenAI(
    model="qwen3-max",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    openai_api_key = load_key("BAILIAN_API_KEY"),
)
#使用@tool装饰器定义工具
@tool
def get_current_date():
    """获取今天日期"""
    return datetime.datetime.today().strftime("%Y-%m-%d")
#大模型绑定工具
llm_with_tools = llm.bind_tools([get_current_date])
#工具容器
all_tools = {"get_current_date":get_current_date}
query = "今天是几月几号"
messages = [query]#存储交互信息
#询问大模型，大模型会选择需要调用的工具，并返回一个工具调用请求
ai_msg = llm_with_tools.invoke(messages)
print('ai_msg--->',ai_msg)
messages.append(ai_msg)
if ai_msg.tool_calls:
    for tool_call in ai_msg.tool_calls:
        selected_tool = all_tools[tool_call['name']]
        tool_msg = selected_tool.invoke(tool_call)
        print('tool_msg--->',tool_msg)
        messages.append(tool_msg)
print(llm_with_tools.invoke(messages))

from langgraph.prebuilt import create_react_agent
agent = create_react_agent(
    model=llm,
    tools=[get_current_date]
)
print(agent.invoke({"messages":[{"role":"user","content":"今天是几月几号"}]}))