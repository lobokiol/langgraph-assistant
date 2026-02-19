import os
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage
import sys
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(parent_dir)
from config.load_key import load_key
# 制定OpenAI的API_KEY。
if not os.environ.get("OPENAI_API_KEY"):
    os.environ["OPENAI_API_KEY"] = load_key("OPENAI_API_KEY")
from langchain_openai import ChatOpenAI
# openai在国内是⽆法直接访问的，需要科学上⽹。这⾥指定base_url是因为使⽤的是openai的国内代理，2233.ai。

llm = ChatOpenAI(
    model="gpt-4o-mini",
    base_url="https://api.gptsapi.net/v1",
    openai_api_key = load_key("OPENAI_API_KEY"),
)
response = llm.invoke([HumanMessage("你是谁？你能帮我解决什么问题？")])
print(response)

if not os.environ.get("BAILIAN_API_KEY"):
    os.environ["BAILIAN_API_KEY"] = load_key("BAILIAN_API_KEY")
llm = ChatOpenAI(
    model="qwen3-max",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    openai_api_key = load_key("BAILIAN_API_KEY"),
)
response = llm.invoke([HumanMessage("你是谁？你能帮我解决什么问题？")])
print(response)


from langgraph.prebuilt import create_react_agent

agent = create_react_agent(
    model = llm,
    tools=[]
)

response = agent.invoke({"messages":[{"role":"user","content":"你是谁？你能帮我解决什么问题？"}]})
print(response)