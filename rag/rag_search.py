from typing import TypedDict,Annotated,List
from operator import add
from langchain_core.messages import HumanMessage,AIMessage,AnyMessage
from langgraph.constants import START,END
from langgraph.graph import StateGraph
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent
from langchain_redis import RedisConfig, RedisVectorStore
from langchain_community.embeddings import DashScopeEmbeddings
from langchain_core.prompts import ChatPromptTemplate
import os
import sys

parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
print("parent_dir", parent_dir)
sys.path.append(parent_dir)
from config.load_key import load_key

llm = ChatOpenAI(
    model="qwen3-max",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    openai_api_key=load_key('BAILIAN_API_KEY')
)
'''
DashScopeEmbeddings 是 LangChain 对阿里云通义千问嵌入模型的封装，它需要：
API 密钥：用于认证阿里云 DashScope 服务
端点配置：用于调用嵌入模型 API
因此DashScopeEmbeddings 在初始化时会检查环境变量
'''
if not os.environ.get("DASHSCOPE_API_KEY"):
    os.environ["DASHSCOPE_API_KEY"] = load_key("BAILIAN_API_KEY")


class State(TypedDict):
    messages : Annotated[List[AnyMessage], add]

def rag_node(state: State):
    embedding_model = DashScopeEmbeddings(model="text-embedding-v1")
    redis_url = "redis://localhost:6379"
    config = RedisConfig(
        index_name="rag",
        redis_url=redis_url
    )

    vector_store = RedisVectorStore(embeddings=embedding_model,config=config)
    retriever = vector_store.as_retriever()

    query = state["messages"][0].content
    relative_segment = retriever.invoke(query,k=2)

    prompt_template = ChatPromptTemplate.from_messages([
    ("system","""
    你是一个答疑机器人，你的任务是根据下述给定的已知信息回答用户的问题。
    已知信息：{context}
    用户问题：{question}
    如果已知信息部包含用户问题的答案，或者已知信息不足以回答用户的问题，请直接回答"我无法回答您的问题"。
    请不要输出一直信息中不包含的信息或答案。
    请用中文回答问题。
    """)
    ])

    text = []
    for segment in relative_segment:
        text.append(segment)
    prompt = prompt_template.invoke({"context":text,"question":query})
    response = llm.invoke(prompt)

    return {"messages":[AIMessage(content=response.content)]}

builder = StateGraph(State)
builder.add_node("rag_node",rag_node)
builder.add_edge(START,"rag_node")
builder.add_edge("rag_node",END)
graph = builder.compile()

result = graph.invoke({
    "messages":[HumanMessage(content="什么是浮动收费？")]
})
print(result)

