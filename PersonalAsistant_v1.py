from operator import add
from typing import TypedDict, Annotated, List
from langchain_core.messages import AnyMessage,HumanMessage,AIMessage
from langgraph.config import get_stream_writer
from langgraph.constants import START, END
from langgraph.graph import StateGraph
from langchain_openai import ChatOpenAI
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent
import asyncio
import os
from langchain_redis import RedisConfig,RedisVectorStore
from langchain_core.prompts import ChatPromptTemplate
from langchain_community.embeddings import DashScopeEmbeddings
from config.load_key import load_key
import sys

#添加父目录到系统路径，以便导入自定义模块
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
print("parent_dir", parent_dir)
sys.path.append(parent_dir)

# 检查环境变量中是否已设置 DASHSCOPE_API_KEY。
# 如果未设置，则从配置文件或密钥管理服务中加载 BAILIAN_API_KEY，
# 并将其赋值给环境变量 DASHSCOPE_API_KEY。
if not os.environ.get("DASHSCOPE_API_KEY"):
    os.environ["DASHSCOPE_API_KEY"] = load_key("BAILIAN_API_KEY")


llm = ChatOpenAI(
    model="qwen3-max",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    openai_api_key=load_key('BAILIAN_API_KEY')
)

class State(TypedDict):
    messages: Annotated[List[AnyMessage], add] #消息列表，使用add操作符进行累加
    type: str #问题类型标识

#定义所有节点类型
nodes = ["supervisor","joke","rag","weather","chatbot","other"]

def supervisor_node(state: State):
    #主节点：负责对用户输入进行分类，决定交由哪个功能节点处理
    print(">>> supervisor_node")
    writer = get_stream_writer() #获取流式写入器，用于输出调试信息
    writer({"node":">>> supervisor_node"})
    #系统提示词，定义分类规则
    system_prompt = """你是一个专业的客服助手，负责对用户的问题进行分类，并将任务分给其他Agent执行。
            如果用户的问题是希望讲一个笑话，那就返回 joke。
            如果用户的问题是企业会计知识相关的内容，那就返回 rag。
            如果用户的问题是查询天气相关的，那就返回 weather。
            如果用户的问题是火车票查询、联网搜索、自驾或骑行路线规划相关的，那就返回chatbot。
            如果是其他的问题，返回 other。
            除了这几个选项外，不要返回任何其他的内容。"""
    prompts = [
    {"role": "system", "content": system_prompt},
    {"role": "user", "content": state["messages"][0].content}
    ]

    # 如果已经有type属性了，表示问题已经交由其他节点处理完成了，就可以直接返回
    if "type" in state:
        writer({
        "supervisor_step": f"已获得{state['type']} 智能体处理结果!"
        })
        return {"type": END}
    else:
        response = llm.invoke(prompts)
        typeRes = response.content
        writer({
            "supervisor_step": f"问题分类结果: {typeRes} "
        })
        if typeRes in nodes:
            return {"type": typeRes}
        else:
            raise ValueError("type is not in (joke,rag,weather,chatbot,other)")

def joke_node(state: State):
    #笑话节点：生成笑话
    print(">>> joke_node")
    writer = get_stream_writer()
    writer({"node": ">>> joke_node"})
    system_prompt = "你是一个笑话大师，根据用户的输入，请写一个不超过100字的笑话。"
    prompts = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": state["messages"][0].content}
    ]
    response = llm.invoke(prompts)
    writer({"joke_result":response.content})
    return {"messages": [AIMessage(content=response.content)], "type": "joke"}

def rag_node(state: State):
    #RAG节点：基于检索增强生成回答企业会计知识问题
    print(">>> rag_node")
    writer = get_stream_writer()
    writer({"node": ">>> rag_node"})
    
    embedding_model = DashScopeEmbeddings(model="text-embedding-v1")
    redis_url = "redis://localhost:6379"
    config = RedisConfig(
        index_name="rag",
        redis_url=redis_url
    )
    vector_store = RedisVectorStore(embedding_model,config=config)
    retriever = vector_store.as_retriever()

    query = state["messages"][0].content
    relative_segments = retriever.invoke(query,k=2)

    prompt_template = ChatPromptTemplate.from_messages([
    ("user","""
    你是一个答疑机器人，你的任务是根据下述给定的已知信息回答用户的问题。
    已知信息：{context}
    用户问题：{question}
    如果已知信息部包含用户问题的答案，或者已知信息不足以回答用户的问题，请直接回答"我无法回答您的问题"。
    请不要输出一直信息中不包含的信息或答案。
    请用中文回答问题。
    """)
    ])

    text = []
    for segment in relative_segments:
        text.append(segment.page_content)

    # # 选择分数最高的信息来回答问题
    # from sklearn.metrics.pairwise import cosine_similarity

    # # 计算用户问题与每条信息的相似度
    # query_embedding = embedding_model.embed_query(query)
    # scores = []
    # for segment in relative_segments:
    #     segment_embedding = embedding_model.embed_query(segment.page_content)
    #     score = cosine_similarity([query_embedding], [segment_embedding])[0][0]
    #     scores.append((score, segment.page_content))

    # # 选择分数最高的信息来回答问题
    # best_segment = max(scores, key=lambda x: x[0])[1]
    # text.append(best_segment)


    prompt = prompt_template.invoke({"context":text,"question":query})
    writer({"prompt":prompt})
    #构造prompt后调用语言模型生成回答，决定哪个合适
    response = llm.invoke(prompt)

    return {"messages": [AIMessage(content=response.content)], "type": "rag"}

def weather_node(state:State):
    #天气节点：使用FastMCP工具查询天气
    print(">>> weather_node")
    writer = get_stream_writer()
    writer({"node":">>>weather_node"})
    system_prompt = "你是一个查询天气的助手，请根据用户的输入，返回查询的天气结果。"
    prompts = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": state["messages"][0].content}
    ]
    #MCP客户端
    fastmcp_client = MultiServerMCPClient(
        {
        'fast_mcp': {
            'url':'http://127.0.0.1:8090/sse',
            'transport':'sse'
            }
        }
    )
    #   获取工具列表，创建ReactAgent，并调用工具生成回答，对话中，再次调用多个工具，故用异步
    tools = asyncio.run(fastmcp_client.get_tools())
    print('tools',tools)
    agent = create_react_agent(
        model=llm,
        tools=tools
    )
    response = asyncio.run(agent.ainvoke({"messages":prompts}))
    writer({"weather_result":response["messages"][-1].content})

    return {"messages": [AIMessage(content=response["messages"][-1].content)], "type": "weather"}

def chatbot_node(state:State):
    #聊天机器人节点：处理复杂查询（路线规划、搜索、预定火车票）
    print(">>> chatbot_node")
    writer = get_stream_writer()
    writer({"node":">>> chatbot_node"})
    try:
        from ToolNode import create_graph
        graph = asyncio.run(create_graph())

        response = asyncio.run(graph.ainvoke({"messages":state["messages"]}))
        ai_message = None
        for msg in reversed(response['messages']):
            if isinstance(msg, AIMessage):
                ai_message = msg
                break
        if ai_message:
            writer({"chatbot_result":ai_message.content})
            return {"messages":[AIMessage(content=ai_message.content)],"type":"chatbot"}
        else:
            writer({"chatbot_result":"未找到有效的响应"})
            return {"messages":[AIMessage(content="未找到有效的响应")],"type":"chatbot"}
    except Exception as e:
        print(f"chatbot_node执行出错: {e}")
        writer({"chatbot_error": str(e)})
        return {"messages": [AIMessage(content=f"处理过程中出现错误: {str(e)}")], "type": "chatbot"}

def medical_node(state:State):
    pass
def other_node(state: State):
    #其他节点：处理无法分类的问题
    print(">>> other_node")
    writer = get_stream_writer()
    writer({"node": ">>> other_node"})
    return {"messages": [AIMessage(content="我暂时无法回答这个问题")], "type": "other"}

#条件路由
def routing_func(state: State):

    # 如果已经处理完成，直接结束
    if state["type"] == END:
        return END
    
    # 根据type路由到相应的节点
    if state["type"] == "joke":
        return "joke_node"
    elif state["type"] == "rag":
        return "rag_node"
    elif state["type"] == "weather":
        return "weather_node"
    elif state["type"] == "chatbot":
        return "chatbot_node"
    elif state["type"] == "supervisor":
        return "supervisor_node"
    else:
        return "other_node"
 
#构建图
builder = StateGraph(State)
#添加节点
builder.add_node("supervisor_node",supervisor_node)
builder.add_node("joke_node",joke_node)
builder.add_node("rag_node",rag_node)
builder.add_node("chatbot_node",chatbot_node) # 存在子图
builder.add_node("weather_node", weather_node)
builder.add_node("other_node",other_node)
#添加边
builder.add_edge(START, "supervisor_node")
builder.add_conditional_edges("supervisor_node", routing_func, ["joke_node","rag_node","weather_node","chatbot_node","other_node",END])
builder.add_edge("joke_node","supervisor_node")
builder.add_edge("rag_node","supervisor_node")
builder.add_edge("weather_node","supervisor_node")
builder.add_edge("chatbot_node","supervisor_node")
builder.add_edge("other_node","supervisor_node")
#构建graph
graph = builder.compile()

if __name__ == "__main__":
    for chunk in graph.stream({"messages":[HumanMessage(content=" 北京天气如何？")]},
                              stream_mode="values"):
        # 在这里可以尝试不同的模式['custom','updates','values']
        print(chunk)
    # print("图形结构:")
    # print(graph.get_graph().draw_ascii())
    
  
    # res = graph.invoke({"messages":[HumanMessage(content="给我讲一个笑话")]},
    #                    config=config,
    #                    stream_mode="constom")
    # print(res)

