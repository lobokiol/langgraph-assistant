from operator import add
from typing import TypedDict, Annotated, List
from langchain_core.messages import AnyMessage, HumanMessage, AIMessage
from langgraph.config import get_stream_writer
from langgraph.constants import START, END
from langgraph.graph import StateGraph
from langgraph.types import interrupt, Command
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


llm = ChatOpenAI(
    model="qwen-plus",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    api_key=load_key("BAILIAN_API_KEY"),
)

nodes = ["joke", "rag", "weather", "chatbot", "other"]


def supervisor_node(state: State):
    """Supervisor节点：负责分类用户问题并等待确认"""
    writer = get_stream_writer()
    writer({"node": ">>> supervisor_node"})

    messages = state.get("messages", [])

    if not messages:
        return {"type": "done"}

    last_message = messages[-1]

    if not isinstance(last_message, HumanMessage):
        return {"type": "done"}

    system_prompt = """你是一个专业的客服助手，负责对用户的问题进行分类。
如果用户的问题是希望讲一个笑话，那就返回 joke。
如果用户的问题是企业会计知识相关的内容，那就返回 rag。
如果用户的问题是查询天气相关的，那就返回 weather。
如果用户的问题是火车票查询、联网搜索、自驾或骑行路线规划相关的，那就返回chatbot。
如果是其他的问题，返回 other。
除了这几个选项外，不要返回任何其他的内容。"""

    prompts = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": last_message.content},
    ]

    response = llm.invoke(prompts)
    # 处理 response.content 可能是列表的情况
    content = response.content
    if isinstance(content, list):
        # 如果是列表，提取文本内容
        content = " ".join([str(item) for item in content])
    ai_type = str(content).strip()

    writer({"ai_classification": ai_type})
    writer({"interrupt": f"AI分类为: {ai_type}"})

    # 打印提示让用户知道该输入什么
    print(f"\n🤖 AI分类为: {ai_type}")
    print(f"   输入 yes 确认，输入 new 提出新问题，或直接输入正确节点名称: {nodes}")

    # 中断等待用户确认
    user_choice_raw = interrupt("waiting_for_confirmation")
    user_choice = str(user_choice_raw).strip().lower()

    if user_choice == "yes":
        return {"type": ai_type, "ai_classification": ai_type}
    elif user_choice == "new":
        while True:
            print("\n🤖 请输入新问题:")
            new_question_raw = interrupt("waiting_for_new_question")
            new_question = str(new_question_raw).strip()

            if not new_question:
                print("🤖 未收到内容，请重新输入。")
                continue

            if new_question.lower() == "new":
                print("🤖 已经处于提问模式，请直接输入具体问题。")
                continue

            break

        return {
            "messages": state["messages"] + [HumanMessage(content=new_question)],
            "type": "supervisor",
        }
    elif user_choice in nodes:
        return {"type": user_choice, "ai_classification": ai_type}
    else:
        return {"type": ai_type, "ai_classification": ai_type}


def joke_node(state: State):
    """笑话节点"""
    print(">>> joke_node")
    writer = get_stream_writer()
    writer({"node": ">>> joke_node"})

    # 检查 messages 是否为空
    if not state.get("messages"):
        return {
            "messages": [AIMessage(content="没有收到用户输入")],
            "type": "supervisor",
        }

    system_prompt = "你是一个笑话大师，根据用户的输入，请写一个不超过100字的笑话。"
    prompts = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": state["messages"][-1].content},
    ]
    response = llm.invoke(prompts)
    writer({"joke_result": response.content})
    print(f"\n🤖 AI: {response.content}\n")
    return {"messages": [AIMessage(content=response.content)], "type": "supervisor"}


def rag_node(state: State):
    """RAG节点"""
    print(">>> rag_node")
    writer = get_stream_writer()
    writer({"node": ">>> rag_node"})

    # 检查 messages 是否为空
    if not state.get("messages"):
        return {
            "messages": [AIMessage(content="没有收到用户输入")],
            "type": "supervisor",
        }

    embdding_model = DashScopeEmbeddings(model="text-embedding-v1")
    redis_url = "redis://localhost:6379"
    config = RedisConfig(index_name="rag", redis_url=redis_url)
    vector_store = RedisVectorStore(embdding_model, config=config)
    retriever = vector_store.as_retriever()

    query = state["messages"][-1].content
    relative_segments = retriever.invoke(query, k=2)

    prompt_template = ChatPromptTemplate.from_messages(
        [
            (
                "user",
                """
    你是一个答疑机器人，你的任务是根据下述给定的已知信息回答用户的问题。
    已知信息：{context}
    用户问题：{question}
    如果已知信息部包含用户问题的答案，或者已知信息不足以回答用户的问题，请直接回答"我无法回答您的问题"。
    请不要输出一直信息中不包含的信息或答案。
    请用中文回答问题。
    """,
            )
        ]
    )

    text = []
    for segment in relative_segments:
        text.append(segment.page_content)

    prompt = prompt_template.invoke({"context": text, "question": query})
    writer({"prompt": prompt})

    response = llm.invoke(prompt)
    print(f"\n🤖 AI: {response.content}\n")
    return {"messages": [AIMessage(content=response.content)], "type": "supervisor"}


def weather_node(state: State):
    """天气节点"""
    print(">>> weather_node")
    writer = get_stream_writer()
    writer({"node": ">>>weather_node"})

    # 检查 messages 是否为空
    if not state.get("messages"):
        return {
            "messages": [AIMessage(content="没有收到用户输入")],
            "type": "supervisor",
        }

    system_prompt = "你是一个查询天气的助手，请根据用户的输入，返回查询的天气结果。"
    prompts = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": state["messages"][-1].content},
    ]
    # MCP客户端
    fastmcp_client = MultiServerMCPClient(
        {
            "fast_mcp": {
                "url": "http://127.0.0.1:8090/sse",
                "transport": "sse",
            }
        }
    )
    tools = asyncio.run(fastmcp_client.get_tools())
    print("tools", tools)
    agent = create_react_agent(model=llm, tools=tools)
    response = asyncio.run(agent.ainvoke({"messages": prompts}))
    result_content = response["messages"][-1].content
    writer({"weather_result": result_content})
    print(f"\n🤖 AI: {result_content}\n")

    return {"messages": [AIMessage(content=result_content)], "type": "supervisor"}


def chatbot_node(state: State):
    """Chatbot节点"""
    print(">>> chatbot_node")
    writer = get_stream_writer()
    writer({"node": ">>> chatbot_node"})
    try:
        from ToolNode import create_graph

        graph = asyncio.run(create_graph())

        response = asyncio.run(graph.ainvoke({"messages": state["messages"]}))
        ai_message = None
        for msg in reversed(response["messages"]):
            if isinstance(msg, AIMessage):
                ai_message = msg
                break
        if ai_message:
            writer({"chatbot_result": ai_message.content})
            print(f"\n🤖 AI: {ai_message.content}\n")
            return {
                "messages": [AIMessage(content=ai_message.content)],
                "type": "supervisor",
            }
        else:
            writer({"chatbot_result": "未找到有效的响应"})
            print("\n🤖 AI: 未找到有效的响应\n")
            return {
                "messages": [AIMessage(content="未找到有效的响应")],
                "type": "supervisor",
            }
    except Exception as e:
        print(f"chatbot_node执行出错: {e}")
        writer({"chatbot_error": str(e)})
        print(f"\n🤖 AI: 处理过程中出现错误: {str(e)}\n")
        return {
            "messages": [AIMessage(content=f"处理过程中出现错误: {str(e)}")],
            "type": "supervisor",
        }


def other_node(state: State):
    """其他问题节点"""
    print(">>> other_node")
    writer = get_stream_writer()
    writer({"node": ">>> other_node"})

    # 检查 messages 是否为空
    if not state.get("messages"):
        return {
            "messages": [AIMessage(content="没有收到用户输入")],
            "type": "supervisor",
        }

    system_prompt = f"""你是一个有帮助的助手，需要回答用户的各种问题。"""
    prompts = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": state["messages"][-1].content},
    ]

    response = llm.invoke(prompts)
    print(f"\n🤖 AI: {response.content}\n")
    return {"messages": [AIMessage(content=response.content)], "type": "supervisor"}


# 条件路由
def routing_func(state: State):
    """路由函数：根据state的type决定下一个节点"""
    current_type = state.get("type", "")

    # 如果已完成，结束流程
    if current_type == "done":
        return END
    # 如果是supervisor，回到supervisor_node（此时会检测是否为HumanMessage）
    elif current_type == "supervisor":
        return "supervisor_node"
    # 其他情况返回对应的节点
    elif current_type in nodes:
        return f"{current_type}_node"
    else:
        return "supervisor_node"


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
builder.add_conditional_edges(
    "supervisor_node",
    routing_func,
    [
        "joke_node",
        "rag_node",
        "weather_node",
        "chatbot_node",
        "other_node",
        "supervisor_node",
        END,
    ],
)
builder.add_edge("joke_node", "supervisor_node")
builder.add_edge("rag_node", "supervisor_node")
builder.add_edge("weather_node", "supervisor_node")
builder.add_edge("chatbot_node", "supervisor_node")
builder.add_edge("other_node", "supervisor_node")

# 构建graph
graph = builder.compile(checkpointer=MemorySaver())


def run_conversation():
    """运行对话循环"""
    print("=" * 50)
    print("🤖 AI助手已启动！")
    print("输入 'quit' 退出程序")
    print("=" * 50)

    while True:
        try:
            # 获取用户输入
            user_input = input("\n👤 请输入您的问题: ").strip()

            if not user_input:
                continue

            lowered = user_input.lower()

            if lowered in ["quit", "exit", "退出"]:
                print("👋 再见！")
                break

            # 顶层 new 指令：请求用户输入新问题
            while lowered == "new":
                print("\n🤖 请输入新问题:")
                user_input = input("👤 您的输入: ").strip()

                if not user_input:
                    continue

                lowered = user_input.lower()

                if lowered in ["quit", "exit", "退出"]:
                    print("👋 再见！")
                    return

                if lowered == "new":
                    continue

            # 每次新对话使用新的 thread_id
            config = {"configurable": {"thread_id": random.randint(1, 10000)}}

            # 初始状态
            current_input = {"messages": [HumanMessage(content=user_input)]}

            # 运行图直到完成
            while True:
                interrupted = False

                for chunk in graph.stream(
                    current_input, config=config, stream_mode="custom"
                ):
                    if "interrupt" in str(chunk):
                        interrupted = True
                        user_response = input("👤 您的输入: ").strip()

                        if not user_response:
                            user_response = ""

                        lowered_response = user_response.lower()

                        if lowered_response in ["quit", "exit", "退出"]:
                            print("👋 再见！")
                            return

                        current_input = Command(resume=user_response)
                        break

                if not interrupted:
                    break

        except KeyboardInterrupt:
            print("\n\n程序被用户中断")
            break
        except Exception as e:
            print(f"执行过程中出现错误: {e}")


if __name__ == "__main__":
    run_conversation()
