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

if not os.environ.get("DASHSCOPE_API_KEY"):
    os.environ["DASHSCOPE_API_KEY"] = load_key("BAILIAN_API_KEY")

class EnhancedMemoryStore:
    """增强的记忆存储管理类"""
    
    def __init__(self, store: BaseStore, embedding_model):
        self.store = store
        self.embedding_model = embedding_model
        # 使用字典跟踪每个用户的记忆键
        self.user_memory_keys = {}
        
    def store_memory(self, user_id: str, content: str, memory_type: str = "general") -> None:
        """存储记忆"""
        namespace = ("memories", user_id)
        memory_id = str(uuid.uuid4())
        memory_data = {
            "data": content,
            "type": memory_type,
            "timestamp": datetime.now().isoformat(),
            "importance": self._calculate_importance(content, memory_type)
        }
        self.store.put(namespace, memory_id, memory_data)
        
        # 跟踪记忆键
        if user_id not in self.user_memory_keys:
            self.user_memory_keys[user_id] = []
        self.user_memory_keys[user_id].append(memory_id)
        
        print(f"✅ 已存储记忆 [{memory_type}]: {content}")
        
    def search_memories(self, user_id: str, query: str, limit: int = 5) -> List[str]:
        """搜索相关记忆"""
        namespace = ("memories", user_id)
        try:
            # 使用搜索功能查找相关记忆
            results = self.store.search(
                namespace, 
                query=query, 
                limit=limit
            )
            memories = []
            for doc in results:
                if hasattr(doc, 'value') and isinstance(doc.value, dict):
                    memories.append(f"[{doc.value.get('type', 'general')}] {doc.value.get('data', '')}")
                elif isinstance(doc, dict):
                    memories.append(f"[{doc.get('type', 'general')}] {doc.get('data', '')}")
            return memories
        except Exception as e:
            print(f"⚠️ 记忆搜索失败: {e}")
            return []
    
    def get_recent_memories(self, user_id: str, limit: int = 3) -> List[str]:
        """获取最近的记忆"""
        namespace = ("memories", user_id)
        try:
            # 使用我们跟踪的键来获取记忆
            if user_id not in self.user_memory_keys or not self.user_memory_keys[user_id]:
                return []
                
            all_memories = []
            # 获取最近的几个记忆键
            recent_keys = self.user_memory_keys[user_id][-limit*2:]  # 获取多一些，然后过滤
            
            for key in recent_keys:
                try:
                    memory_data = self.store.get(namespace, key)
                    if memory_data and isinstance(memory_data, dict):
                        all_memories.append({
                            "data": memory_data.get("data", ""),
                            "type": memory_data.get("type", "general"),
                            "timestamp": memory_data.get("timestamp", ""),
                            "key": key
                        })
                except Exception as e:
                    print(f"获取记忆 {key} 失败: {e}")
                    continue
            
            # 按时间戳排序并限制数量
            recent_memories = sorted(
                all_memories, 
                key=lambda x: x.get("timestamp", ""), 
                reverse=True
            )[:limit]
            
            return [f"[{m.get('type', 'general')}] {m['data']}" for m in recent_memories]
        except Exception as e:
            print(f"⚠️ 获取最近记忆失败: {e}")
            return []
    
    def get_all_memories(self, user_id: str) -> List[Dict]:
        """获取所有记忆（用于调试）"""
        namespace = ("memories", user_id)
        try:
            all_memories = []
            if user_id not in self.user_memory_keys:
                return []
                
            for key in self.user_memory_keys[user_id]:
                try:
                    memory_data = self.store.get(namespace, key)
                    if memory_data:
                        all_memories.append(memory_data)
                except Exception as e:
                    print(f"获取记忆 {key} 失败: {e}")
                    continue
            return all_memories
        except Exception as e:
            print(f"获取所有记忆失败: {e}")
            return []
    
    def _calculate_importance(self, content: str, memory_type: str) -> float:
        """计算记忆的重要性分数"""
        importance_score = 0.5  # 基础分数
        
        # 根据内容关键词调整重要性
        important_keywords = ["喜欢", "讨厌", "重要", "记住", "生日", "名字", "过敏", "住在"]
        for keyword in important_keywords:
            if keyword in content:
                importance_score += 0.2
                
        # 根据记忆类型调整重要性
        if memory_type == "preference":
            importance_score += 0.3
        elif memory_type == "personal":
            importance_score += 0.2
        elif memory_type == "important":
            importance_score += 0.4
            
        return min(importance_score, 1.0)  # 确保不超过1.0

class State(TypedDict):
    messages: Annotated[List[AnyMessage], add]
    type: str
    ai_classification: str  # 存储AI的分类结果
    need_human_approval: bool  # 标记是否需要人工审核
    memory_context: str  # 存储记忆上下文

llm = ChatOpenAI(
    model="qwen-plus",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    openai_api_key=load_key('BAILIAN_API_KEY')
)

# 初始化记忆存储
in_memory_store = InMemoryStore()
embedding_model = DashScopeEmbeddings(model="text-embedding-v1")
memory_manager = EnhancedMemoryStore(in_memory_store, embedding_model)

def filter_messages(messages: List[BaseMessage], max_short_term: int = 6) -> List[BaseMessage]:
    """
    过滤消息，实现短期记忆功能
    Args:
        messages: 消息列表
        max_short_term: 短期记忆最大保留消息数
    Returns:
        过滤后的消息列表
    """
    if len(messages) <= max_short_term:
        return messages
    # 保留系统消息和最近的对话
    return messages[-max_short_term:]

def extract_memory_type(content: str) -> str:
    """
    根据内容提取记忆类型
    """
    content_lower = content.lower()
    if any(word in content_lower for word in ["喜欢", "讨厌", "爱", "不喜欢", "爱吃"]):
        return "preference"
    elif any(word in content_lower for word in ["我是", "我叫", "我的名字", "我住在", "生日"]):
        return "personal"
    elif any(word in content_lower for word in ["重要", "记住", "别忘了", "过敏"]):
        return "important"
    else:
        return "general"

def should_store_memory(content: str) -> bool:
    """
    判断是否应该存储为长期记忆
    """
    # 简单的启发式规则
    trigger_phrases = [
        "喜欢", "讨厌", "我是", "我叫", "我的名字", 
        "我住在", "生日", "重要", "记住", "过敏"
    ]
    return any(phrase in content for phrase in trigger_phrases)

def get_memory_context(state: State, config: Dict) -> str:
    """
    获取记忆上下文 - 增强多轮对话理解
    """
    # 安全地获取用户ID
    user_id = "default_user"
    if config and "configurable" in config and "thread_id" in config["configurable"]:
        user_id = str(config["configurable"]["thread_id"])
    
    # 获取当前消息内容和对话历史
    if not state["messages"]:
        return ""
    
    # 获取当前消息和最近的对话历史
    current_message = state["messages"][-1]
    current_content = current_message.content if hasattr(current_message, 'content') else str(current_message)
    
    # 获取对话历史（最近的几轮对话）
    conversation_history = []
    for msg in state["messages"][-5:]:  # 获取最近5条消息作为上下文
        if isinstance(msg, HumanMessage):
            conversation_history.append(f"用户: {msg.content}")
        elif isinstance(msg, AIMessage):
            conversation_history.append(f"助手: {msg.content}")
    
    # 构建对话上下文
    conversation_context = "\n".join(conversation_history[-3:])  # 使用最近3轮对话
    
    # 长期记忆逻辑 - 使用对话上下文进行搜索
    search_query = current_content
    if len(conversation_history) > 1:
        # 如果有对话历史，结合历史进行搜索
        search_query = f"{conversation_context}\n当前问题: {current_content}"
    
    relevant_memories = memory_manager.search_memories(user_id, search_query)
    recent_memories = memory_manager.get_recent_memories(user_id)
    
    # 构建记忆上下文
    memory_context = ""
    
    # 添加上一轮对话的上下文（专门处理"上海呢"这类简略问法）
    if conversation_history and len(conversation_history) >= 2:
        memory_context += "💬 对话上下文:\n" + conversation_context + "\n\n"
    
    if relevant_memories:
        memory_context += "📚 相关长期记忆:\n" + "\n".join(relevant_memories[:3]) + "\n\n"
    if recent_memories:
        memory_context += "🕒 近期记忆:\n" + "\n".join(recent_memories) + "\n\n"
    
    # 存储新的长期记忆
    if should_store_memory(current_content):
        memory_type = extract_memory_type(current_content)
        memory_manager.store_memory(user_id, current_content, memory_type)
    
    return memory_context


def add_memory_to_messages(state: State, memory_context: str) -> List[AnyMessage]:
    """
    将记忆上下文添加到消息中 - 增强上下文理解
    """
    if not memory_context:
        return state["messages"]
    
    # 创建带有记忆上下文的系统消息
    memory_system_message = SystemMessage(content=f"""你是一个有帮助的助手，具有记忆功能。请仔细分析对话上下文和记忆信息来理解用户的真实意图。

    以下是相关的上下文信息：

    {memory_context}

    重要提示：
    1. 当用户使用简略表达时，请结合对话历史推断完整含义
    2. 当用户的问题涉及之前讨论过的内容时，请保持一致性
    3. 基于记忆信息提供个性化的回答""")
    
    # 过滤消息（短期记忆）
    filtered_messages = filter_messages(state["messages"])
    
    # 查找是否已有系统消息
    system_message_index = -1
    for i, msg in enumerate(filtered_messages):
        if isinstance(msg, SystemMessage):
            system_message_index = i
            break
    
    if system_message_index >= 0:
        # 替换现有的系统消息
        filtered_messages[system_message_index] = memory_system_message
    else:
        # 在开头添加系统消息
        filtered_messages = [memory_system_message] + filtered_messages
    
    return filtered_messages


nodes = ["supervisor", "joke", "rag", "weather", "chatbot", "other"]

def supervisor_node(state: State):
    print(">>> supervisor_node")
    writer = get_stream_writer()
    writer({"node": ">>> supervisor_node"})
    
    # 如果已经有type属性了，并且不是supervisor，表示问题已经交由其他节点处理完成了
    '''
    if "type" in state and state["type"] != "supervisor" and not state.get("need_human_approval"):
        writer({
            "supervisor_step": f"已获得{state['type']} 智能体处理结果!"
        })
        return {"type": END}
    '''
    
    # 检查是否需要人工审核并且已经处理过人工反馈
    if state.get("need_human_approval"):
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
    
    # 获取记忆上下文
    memory_context = state.get("memory_context", "")
    
    system_prompt = f"""你是一个笑话大师，根据用户的输入，请写一个不超过100字的笑话。
    
    {memory_context if memory_context else ''}
    
    如果记忆中有用户的偏好信息，可以尝试结合这些信息来创作更个性化的笑话。"""
    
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
    
    # 获取记忆上下文
    memory_context = state.get("memory_context", "")
    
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
    ("user",f"""
    你是一个答疑机器人，你的任务是根据下述给定的已知信息回答用户的问题。
    
    {memory_context if memory_context else ''}
    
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
    
    # 获取记忆上下文
    memory_context = state.get("memory_context", "")
    
    system_prompt = f"""你是一个查询天气的助手，请根据用户的输入，返回查询的天气结果。
    
    {memory_context if memory_context else ''}
    
    如果记忆中有用户的位置偏好或其他相关信息，可以结合这些信息提供更个性化的天气建议。"""
    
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

        # 如果有记忆上下文，将其传递给chatbot
        memory_context = state.get("memory_context", "")
        if memory_context:
            # 将记忆上下文添加到消息中
            memory_message = SystemMessage(content=f"记忆上下文信息：\n{memory_context}")
            enhanced_messages = [memory_message] + state["messages"]
        else:
            enhanced_messages = state["messages"]

        response = asyncio.run(graph.ainvoke({"messages": enhanced_messages}))
        ai_message = None
        for msg in reversed(response['messages']):
            if isinstance(msg, AIMessage):
                ai_message = msg
                break
        if ai_message:
            writer({"chatbot_result": ai_message.content})
            return {"messages": [HumanMessage(content=ai_message.content)], "type": "chatbot"}
        else:
            writer({"chatbot_result": "未找到有效的响应"})
            return {"messages": [HumanMessage(content="未找到有效的响应")], "type": "chatbot"}
    except Exception as e:
        print(f"chatbot_node执行出错: {e}")
        writer({"chatbot_error": str(e)})
        return {"messages": [AIMessage(content=f"处理过程中出现错误: {str(e)}")], "type": "chatbot"}

def other_node(state: State):
    print(">>> other_node")
    writer = get_stream_writer()
    writer({"node": ">>> other_node"})
    
    # 获取记忆上下文
    memory_context = state.get("memory_context", "")
    
    system_prompt = f"""你是一个有帮助的助手，需要回答用户的各种问题。
    
    {memory_context if memory_context else ''}
    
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

# 记忆增强的节点包装器
def create_memory_enhanced_node(node_func):
    """创建带有记忆功能的节点包装器"""
    def wrapper(state: State, config: Dict = None):
        # 获取记忆上下文
        memory_context = get_memory_context(state, config or {})
        
        # 更新状态中的记忆上下文
        state["memory_context"] = memory_context
        
        # 将记忆上下文添加到消息中
        if memory_context:
            state["messages"] = add_memory_to_messages(state, memory_context)
        
        # 调用原始节点函数
        return node_func(state)
    
    return wrapper

# 构建图
builder = StateGraph(State)
# 添加节点（使用记忆增强的包装器）
builder.add_node("supervisor_node", create_memory_enhanced_node(supervisor_node))
builder.add_node("joke_node", create_memory_enhanced_node(joke_node))
builder.add_node("rag_node", create_memory_enhanced_node(rag_node))
builder.add_node("chatbot_node", create_memory_enhanced_node(chatbot_node))
builder.add_node("weather_node", create_memory_enhanced_node(weather_node))
builder.add_node("other_node", create_memory_enhanced_node(other_node))
# 添加边
builder.add_edge(START, "supervisor_node")
builder.add_conditional_edges("supervisor_node", routing_func, ["joke_node", "rag_node", "weather_node", "chatbot_node", "other_node", END, "supervisor_node"])
builder.add_edge("joke_node", "supervisor_node")
builder.add_edge("rag_node", "supervisor_node")
builder.add_edge("weather_node", "supervisor_node")
builder.add_edge("chatbot_node", "supervisor_node")
builder.add_edge("other_node", "supervisor_node")
# 构建graph
checkpointer = InMemorySaver()
graph = builder.compile(checkpointer=checkpointer, store=in_memory_store)

# 修改主函数以支持记忆功能
if __name__ == "__main__":
    config = {
        "configurable": {
            "thread_id": 1
        }
    }
    
    print("开始运行图...")
    print("提示：系统现在具有长短期记忆功能！")
    
    # 交互式对话
    while True:
        try:
            user_input = input("\n👤 请输入您的问题 (输入 'quit' 退出): ").strip()
            if user_input.lower() in ['quit', 'exit', '退出']:
                print("👋 再见！")
                break
            if not user_input:
                continue
                
            # 初始状态
            initial_state = {"messages": [HumanMessage(content=user_input)]}
            
            # 运行图
            for chunk in graph.stream(initial_state, config=config, stream_mode="custom"):
                print('chunk', chunk)
                
                # 检查是否中断，等待人工输入
                if "interrupt" in str(chunk):
                    user_input = input("请输入您的选择: ").strip()
                    print(f"\n使用用户输入恢复图: {user_input}")
                    
                    # 使用Command恢复图
                    for resume_chunk in graph.stream(Command(resume=user_input), config=config, stream_mode="values"):
                        print('resume_chunk', resume_chunk)
                    break  # 恢复后退出循环
                    
        except KeyboardInterrupt:
            print("\n\n⏹️ 程序被用户中断")
            break
        except Exception as e:
            print(f"执行过程中出现错误: {e}")