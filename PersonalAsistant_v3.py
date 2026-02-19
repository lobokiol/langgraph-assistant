from operator import add
from typing import TypedDict, Annotated, List
from langchain_core.messages import AnyMessage, HumanMessage, AIMessage, BaseMessage, SystemMessage
from langgraph.config import get_stream_writer
from langgraph.constants import START, END
from langgraph.graph import StateGraph
from langgraph.types import interrupt,Command
from langgraph.checkpoint.memory import InMemorySaver
from langchain_openai import ChatOpenAI
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent
import asyncio
import os
from langchain_redis import RedisConfig, RedisVectorStore
from langchain_core.prompts import ChatPromptTemplate
from langchain_community.embeddings import DashScopeEmbeddings
from config.load_key import load_key
import json
from typing import Dict
import uuid
from datetime import datetime
from langgraph.store.memory import InMemoryStore
from langgraph.store.base import BaseStore
from langchain_core.runnables import RunnableConfig

if not os.environ.get("DASHSCOPE_API_KEY"):
    os.environ["DASHSCOPE_API_KEY"] = load_key("BAILIAN_API_KEY")

class MemoryManager:
    """简化的记忆管理器"""
    
    def __init__(self, store: BaseStore):
        self.store = store
        self.user_memories = {}  # {user_id: [memory_data]}
        
    def store_memory(self, user_id: str, content: str, memory_type: str = "general") -> None:
        """存储用户记忆"""
        if user_id not in self.user_memories:
            self.user_memories[user_id] = []
            
        memory_data = {
            "id": str(uuid.uuid4()),#用户唯一标识符
            "content": content,
            "type": memory_type,
            "timestamp": datetime.now().isoformat()
        }
        
        self.user_memories[user_id].append(memory_data)
        print(f"✅ 已存储记忆 [{memory_type}]: {content}")
        
    def get_relevant_memories(self, user_id: str, query: str, limit: int = 3) -> List[str]:
        """获取相关记忆（简化版：基于关键词匹配）"""
        if user_id not in self.user_memories:
            return []
            
        memories = self.user_memories[user_id]
        relevant = []
        
        for memory in memories[-10:]:  # 检查最近10条记忆
            content = memory["content"].lower()
            if any(keyword in content for keyword in query.lower().split()):
                relevant.append(f"[{memory['type']}] {memory['content']}")
                
        return relevant[:limit]
    
    def get_recent_memories(self, user_id: str, limit: int = 3) -> List[str]:
        """获取最近的记忆"""
        if user_id not in self.user_memories:
            return []
            
        recent = self.user_memories[user_id][-limit:]
        return [f"[{m['type']}] {m['content']}" for m in recent]

class State(TypedDict):
    messages: Annotated[List[AnyMessage], add]
    type: str
    ai_classification: str
    memory_context: str

llm = ChatOpenAI(
    model="qwen-plus",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    openai_api_key=load_key('BAILIAN_API_KEY')
)

# 初始化记忆管理器
memory_manager = MemoryManager(InMemoryStore())

def should_remember(content: str) -> bool:
    """判断内容是否需要长期记忆"""
    memory_keywords = ["喜欢", "讨厌", "我是", "我叫", "生日", "重要", "记住", "过敏", "住在"]
    return any(keyword in content for keyword in memory_keywords)

def get_memory_type(content: str) -> str:
    """获取记忆类型"""
    if any(word in content for word in ["喜欢", "讨厌", "爱"]):
        return "preference"
    elif any(word in content for word in ["我是", "我叫", "生日" ,"住在"]):
        return "personal" 
    elif any(word in content for word in ["重要", "记住", "过敏"]):
        return "important"
    else:
        return "general"

def build_memory_context(state: State, config: RunnableConfig) -> str:
    """构建记忆上下文"""
    user_id = config.get("configurable", {}).get("thread_id", "default_user")
    
    if not state["messages"]:
        return ""
    
    # 获取当前消息内容
    current_msg = state["messages"][-1]
    current_content = getattr(current_msg, 'content', str(current_msg))
    
    # 存储需要记忆的内容
    if should_remember(current_content):
        memory_type = get_memory_type(current_content)
        memory_manager.store_memory(user_id, current_content, memory_type)
    
    # 获取相关记忆
    relevant_memories = memory_manager.get_relevant_memories(user_id, current_content)
    recent_memories = memory_manager.get_recent_memories(user_id)
    
    # 构建上下文
    context_parts = []
    
    if relevant_memories:
        context_parts.append("📚 相关记忆:\n" + "\n".join(relevant_memories))
    
    if recent_memories:
        context_parts.append("🕒 近期记忆:\n" + "\n".join(recent_memories))
    
    return "\n\n".join(context_parts) if context_parts else ""


# 节点定义保持不变
nodes = ["supervisor", "joke", "rag", "weather", "chatbot", "other"]

def supervisor_node(state: State):
    print(">>> supervisor_node")
    writer = get_stream_writer()
    writer({"node": ">>> supervisor_node"})
    
    system_prompt = """你是一个专业的客服助手，负责对用户的问题进行分类，并将任务分给其他Agent执行。
            如果用户的问题是希望讲一个笑话，那就返回 joke。
            如果用户的问题是企业会计知识相关的内容，那就返回 rag。
            如果用户的问题是查询天气相关的，那就返回 weather。
            如果用户的问题是火车票查询、联网搜索、自驾或骑行路线规划相关的，那就返回chatbot。
            如果是其他的问题，返回 other。
            除了这几个选项外，不要返回任何其他的内容。"""
    prompts = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": state["messages"][-1].content}
    ]

    response = llm.invoke(prompts)
    writer({
        "supervisor_step": f"prompts: {prompts}"
    })
    typeRes = response.content
    writer({
        "supervisor_step": f"AI分类结果: {typeRes}"
    })
    
    if typeRes in nodes:
        writer({
            "interrupt": "等待人工确认分类结果...",
            "ai_classification": typeRes,
            "available_nodes": nodes
        })
        
        human_response = interrupt(f"AI将问题分类为: '{typeRes}'。请确认是否正确？\n"
                                  f"输入 'yes' 确认，或直接输入正确的分类节点: {nodes}")
        
        human_response = human_response.strip().lower()
        if human_response in ["yes", "y", "是", "确认", "正确"]:
            final_type = typeRes
        elif human_response in nodes:
            final_type = human_response
            writer({
                "supervisor_step": f"用户重新指定分类为: {human_response}"
            })
        else:
            final_type = typeRes
        
        return {"type": final_type, "ai_classification": typeRes}
    else:
        raise ValueError("type is not in (joke,rag,weather,chatbot,other)")

def joke_node(state: State):
    print(">>> joke_node")
    writer = get_stream_writer()
    writer({"node": ">>> joke_node"})
    
    memory_context = state.get("memory_context", "")
    
    system_prompt = f"""你是一个笑话大师，根据用户的输入，请写一个不超过100字的笑话。
    
    {memory_context}
    
    如果记忆中有用户的偏好信息，可以尝试结合这些信息来创作更个性化的笑话。"""
    
    prompts = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": state["messages"][-1].content}
    ]
    response = llm.invoke(prompts)
    writer({"joke_result": response.content})
    return {"messages": [AIMessage(content=response.content)], "type": "joke"}

def rag_node(state: State):
    print(">>> rag_node")
    writer = get_stream_writer()
    writer({"node": ">>> rag_node"})
    
    memory_context = state.get("memory_context", "")
    
    embdding_model = DashScopeEmbeddings(model="text-embedding-v1")
    redis_url = "redis://localhost:6379"
    config = RedisConfig(
    index_name="rag",
    redis_url=redis_url
    )
    vector_store = RedisVectorStore(embdding_model, config=config)
    retriever = vector_store.as_retriever()

    query = state["messages"][-1].content
    relative_segments = retriever.invoke(query, k=2)

    prompt_template = ChatPromptTemplate.from_messages([
    ("user",f"""
    你是一个答疑机器人，你的任务是根据下述给定的已知信息回答用户的问题。
    
    {memory_context}
    
    已知信息：{{context}}
    用户问题：{{question}}
    
    如果已知信息不包含用户问题的答案，或者已知信息不足以回答用户的问题，请直接回答"我无法回答您的问题"。
    请不要输出已知信息中不包含的信息或答案。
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
    
    memory_context = state.get("memory_context", "")
    
    system_prompt = f"""你是一个查询天气的助手，请根据用户的输入，返回查询的天气结果。
    
    {memory_context}
    
    如果记忆中有用户的位置偏好或其他相关信息，可以结合这些信息提供更个性化的天气建议。"""
    
    prompts = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": state["messages"][-1].content}
    ]
    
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

        memory_context = state.get("memory_context", "")
        if memory_context:
            memory_message = SystemMessage(content=f"记忆上下文信息：\n{memory_context}")
            enhanced_messages = [memory_message] + state["messages"]
        else:
            enhanced_messages = state["messages"]

        writer({"enhanced_messages": enhanced_messages})

        response = asyncio.run(graph.ainvoke({"messages": enhanced_messages}))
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
    
    memory_context = state.get("memory_context", "")
    
    system_prompt = f"""你是一个有帮助的助手，需要回答用户的各种问题。
    
    {memory_context}
    
    请基于用户的记忆信息提供更贴切的回答。"""
    
    prompts = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": state["messages"][-1].content}
    ]
    
    response = llm.invoke(prompts)
    return {"messages": [AIMessage(content=response.content)], "type": "other"}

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

#装饰器函数
def create_memory_enhanced_node(node_func):
    """创建带有记忆功能的节点"""
    def wrapper(state: State, config: RunnableConfig = None):
        config = config or {}
        memory_context = build_memory_context(state, config)
        state["memory_context"] = memory_context
        
        return node_func(state)
    
    return wrapper

# 构建图
builder = StateGraph(State)
builder.add_node("supervisor_node", supervisor_node)
builder.add_node("joke_node", create_memory_enhanced_node(joke_node))
builder.add_node("rag_node", create_memory_enhanced_node(rag_node))
builder.add_node("chatbot_node", create_memory_enhanced_node(chatbot_node))
builder.add_node("weather_node", create_memory_enhanced_node(weather_node))
builder.add_node("other_node", create_memory_enhanced_node(other_node))

builder.add_edge(START, "supervisor_node")
builder.add_conditional_edges("supervisor_node", routing_func, ["joke_node", "rag_node", "weather_node", "chatbot_node", "other_node", END, "supervisor_node"])
builder.add_edge("joke_node", "supervisor_node")
builder.add_edge("rag_node", "supervisor_node")
builder.add_edge("weather_node", "supervisor_node")
builder.add_edge("chatbot_node", "supervisor_node")
builder.add_edge("other_node", "supervisor_node")

checkpointer = InMemorySaver()
graph = builder.compile(checkpointer=checkpointer)

if __name__ == "__main__":
    config = {
        "configurable": {
            "thread_id": 1
        }
    }
    
    print("开始运行图...")
    print("提示：系统现在具有长短期记忆功能！")
    
    while True:
        try:
            user_input = input("\n👤 请输入您的问题 (输入 'quit' 退出): ").strip()
            if user_input.lower() in ['quit', 'exit', '退出']:
                print("👋 再见！")
                break
            if not user_input:
                continue
                
            initial_state = {"messages": [HumanMessage(content=user_input)]}
            
            for chunk in graph.stream(initial_state, config=config, stream_mode="custom"):
                print('chunk', chunk)
                
                if "interrupt" in str(chunk):
                    user_input = input("请输入您的选择: ").strip()
                    print(f"\n使用用户输入恢复图: {user_input}")
                    
                    for resume_chunk in graph.stream(Command(resume=user_input), config=config, stream_mode="values"):
                        print('resume_chunk', resume_chunk)
                    break
                    
        except KeyboardInterrupt:
            print("\n\n⏹️ 程序被用户中断")
            break
        except Exception as e:
            print(f"执行过程中出现错误: {e}")