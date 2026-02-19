from operator import add
from typing import TypedDict, Annotated, List
from langchain_core.messages import AnyMessage, HumanMessage, AIMessage
from langgraph.config import get_stream_writer
from langgraph.constants import START, END
from langgraph.graph import StateGraph
from langgraph.types import interrupt,Command
from langgraph.checkpoint.memory import MemorySaver
from langchain_openai import ChatOpenAI
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent
import asyncio
import os
import random
from langchain_redis import RedisConfig, RedisVectorStore
from langchain_core.prompts import ChatPromptTemplate
from langchain_community.embeddings import DashScopeEmbeddings
from config.load_key import load_key

if not os.environ.get("DASHSCOPE_API_KEY"):
    os.environ["DASHSCOPE_API_KEY"] = load_key("BAILIAN_API_KEY")

class State(TypedDict):
    messages: Annotated[List[AnyMessage], add]
    type: str
    ai_classification: str  # 存储AI的分类结果
    need_human_approval: bool  # 标记是否需要人工审核

llm = ChatOpenAI(
    model="qwen-plus",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    openai_api_key=load_key('BAILIAN_API_KEY')
)

nodes = ["supervisor", "joke", "rag", "weather", "chatbot", "other"]

def supervisor_node(state: State):
    print(">>> supervisor_node")
    writer = get_stream_writer()
    writer({"node": ">>> supervisor_node"})
    
    # 如果已经有type属性了，并且不是supervisor，表示问题已经交由其他节点处理完成了
    if "type" in state and state["type"] != "supervisor" and not state.get("need_human_approval"):
        writer({
            "supervisor_step": f"已获得{state['type']} 智能体处理结果!"
        })
        return {"type": END}
    
    # 检查是否需要人工审核并且已经处理过人工反馈
    if state.get("need_human_approval"):
        # 这里应该通过Command获取人工反馈，但为了简化，我们假设人工反馈已经处理
        # 在实际使用中，interrupt会暂停流程，通过Command恢复
        writer({
            "supervisor_step": "人工确认已完成，继续执行原分类"
        })
        # 使用之前AI的分类结果继续执行
        final_type = state.get("ai_classification", "other")
        return {"type": final_type, "need_human_approval": False}
    
    # 根据用户输入对输入进行分类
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

    response = llm.invoke(prompts)
    typeRes = response.content
    writer({
        "supervisor_step": f"AI分类结果: {typeRes}"
    })
    
    if typeRes in nodes:
        # 中断流程，等待人工确认
        writer({
            "interrupt": "等待人工确认分类结果...",
            "ai_classification": typeRes,
            "available_nodes": nodes
        })
        # 这里会暂停执行，等待人工输入
        human_response = interrupt(f"AI将问题分类为: '{typeRes}'。请确认是否正确？\n"
                                  f"输入 'yes' 确认，或直接输入正确的分类节点: {nodes}")
        
        # 处理人工反馈
        human_response = human_response.strip().lower()
        if human_response in ["yes", "y", "是", "确认", "正确"]:
            # 用户确认，使用AI的分类结果
            final_type = typeRes
        elif human_response in nodes:
            # 用户指定了新的分类
            final_type = human_response
            writer({
                "supervisor_step": f"用户重新指定分类为: {human_response}"
            })
        else:
            # 用户输入了其他内容，使用AI的分类结果
            final_type = typeRes
        
        return {"type": final_type, "ai_classification": typeRes, "need_human_approval": False}
    else:
        raise ValueError("type is not in (joke,rag,weather,chatbot,other)")

def joke_node(state: State):
    print(">>> joke_node")
    writer = get_stream_writer()
    writer({"node": ">>> joke_node"})
    system_prompt = "你是一个笑话大师，根据用户的输入，请写一个不超过100字的笑话。"
    prompts = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": state["messages"][0].content}
    ]
    response = llm.invoke(prompts)
    writer({"joke_result": response.content})
    return {"messages": [AIMessage(content=response.content)], "type": "joke"}

def rag_node(state: State):
    print(">>> rag_node")
    writer = get_stream_writer()
    writer({"node": ">>> rag_node"})
    
    embdding_model = DashScopeEmbeddings(model="text-embedding-v1")
    redis_url = "redis://localhost:6379"
    config = RedisConfig(
    index_name="rag",
    redis_url=redis_url
    )
    vector_store = RedisVectorStore(embdding_model, config=config)
    retriever = vector_store.as_retriever()

    query = state["messages"][0].content
    relative_segments = retriever.invoke(query, k=2)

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

    prompt = prompt_template.invoke({"context": text, "question": query})
    writer({"prompt": prompt})

    response = llm.invoke(prompt)

    return {"messages": [AIMessage(content=response.content)], "type": "rag"}

def weather_node(state: State):
    print(">>> weather_node")
    writer = get_stream_writer()
    writer({"node": ">>>weather_node"})
    system_prompt = "你是一个查询天气的助手，请根据用户的输入，返回查询的天气结果。"
    prompts = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": state["messages"][0].content}
    ]
    # MCP客户端
    fastmcp_client = MultiServerMCPClient(
        {
        'fast_mcp': {
            'url': 'http://127.0.0.1:8090/sse',
            'transport': 'sse'
            }
        }
    )
    tools = asyncio.run(fastmcp_client.get_tools())
    print('tools', tools)
    agent = create_react_agent(
        model=llm,
        tools=tools
    )
    response = asyncio.run(agent.ainvoke({"messages": prompts}))
    writer({"weather_result": response["messages"][-1].content})

    return {"messages": [AIMessage(content=response["messages"][-1].content)], "type": "weather"}

def chatbot_node(state: State):
    print(">>> chatbot_node")
    writer = get_stream_writer()
    writer({"node": ">>> chatbot_node"})
    try:
        from ToolNode import create_graph
        graph = asyncio.run(create_graph())

        response = asyncio.run(graph.ainvoke({"messages": state["messages"]}))
        ai_message = None
        for msg in reversed(response['messages']):
            if isinstance(msg, AIMessage):
                ai_message = msg
                break
        if ai_message:
            writer({"chatbot_result": ai_message.content})
            return {"messages": [AIMessage(content=ai_message.content)], "type": "chatbot"}
        else:
            writer({"chatbot_result": "未找到有效的响应"})
            return {"messages": [AIMessage(content="未找到有效的响应")], "type": "chatbot"}
    except Exception as e:
        print(f"chatbot_node执行出错: {e}")
        writer({"chatbot_error": str(e)})
        return {"messages": [AIMessage(content=f"处理过程中出现错误: {str(e)}")], "type": "chatbot"}

def other_node(state: State):
    print(">>> other_node")
    writer = get_stream_writer()
    writer({"node": ">>> other_node"})
    return {"messages": [AIMessage(content="我暂时无法回答这个问题")], "type": "other"}

# 条件路由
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

# 构建图
builder = StateGraph(State)
# 添加节点
builder.add_node("supervisor_node", supervisor_node)
builder.add_node("joke_node", joke_node)
builder.add_node("rag_node", rag_node)
builder.add_node("chatbot_node", chatbot_node)
builder.add_node("weather_node", weather_node)
builder.add_node("other_node", other_node)
# 添加边
builder.add_edge(START, "supervisor_node")
builder.add_conditional_edges("supervisor_node", routing_func, ["joke_node", "rag_node", "weather_node", "chatbot_node", "other_node", END, "supervisor_node"])
builder.add_edge("joke_node", "supervisor_node")
builder.add_edge("rag_node", "supervisor_node")
builder.add_edge("weather_node", "supervisor_node")
builder.add_edge("chatbot_node", "supervisor_node")
builder.add_edge("other_node", "supervisor_node")
# 构建graph
graph = builder.compile(checkpointer=MemorySaver())

if __name__ == "__main__":

    config = {
        "configurable": {
            "thread_id": random.randint(1, 10000)
        }
    }
    
    # 初始状态
    initial_state = {"messages": [HumanMessage(content="北京天气怎么样？")]}
    
    print("开始运行图...")
    # 运行图
    try:
        for chunk in graph.stream(initial_state, config=config, stream_mode="custom"):
            print('chunk',chunk)
            
            # 检查是否中断，等待人工输入
            if "interrupt" in str(chunk):
                user_input = input("请输入您的选择: ").strip()
                print(f"\n使用用户输入恢复图: {user_input}")
                
                # 使用Command恢复图
                for resume_chunk in graph.stream(Command(resume=user_input), config=config, stream_mode="values"):
                    print('resume_chunk',resume_chunk)
                break  # 恢复后退出循环
    except Exception as e:
        print(f"执行过程中出现错误: {e}")