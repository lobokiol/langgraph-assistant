from langgraph.checkpoint.memory import InMemorySaver
from langgraph.store.memory import InMemoryStore
from langgraph.prebuilt import create_react_agent
import os
import sys
from langchain_openai import ChatOpenAI
from langchain_mcp_adapters.client import MultiServerMCPClient
import asyncio

parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
print("parent_dir", parent_dir)
sys.path.append(parent_dir)

from config.load_key import load_key

# 在异步函数内部创建MCP客户端
fastmcp_server_config = {
    'url': 'http://127.0.0.1:8090/sse',
    'transport': 'sse'
}

# 创建MCP客户端并确保正确连接
mcp_client = MultiServerMCPClient({
    'fast_mcp': fastmcp_server_config,
}) 
    
# 获取可用工具
tools = asyncio.run(mcp_client.get_tools())
print('可用工具:', [tool.name for tool in tools])

# 初始化LLM
llm = ChatOpenAI(
    model="qwen3-max",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    openai_api_key=load_key('BAILIAN_API_KEY')
)

# 创建检查点存储和长期记忆存储
checkpointer = InMemorySaver()
memory_store = InMemoryStore()

# 创建代理
agent = create_react_agent(
    llm,
    tools=tools,
    prompt="你是一个生活场景的助手，请根据用户的输入，返回相应的结果。同时记住用户的偏好。",
    checkpointer=checkpointer,
    store=memory_store  # 添加长期记忆存储
)

config = {
    "configurable": {
        "thread_id": "1"
    }
}

# 存储用户偏好到长期记忆
def store_user_preference(user_id, preference_key, preference_value):
    memory_store.put(
        namespace="user_preferences", 
        key=f"user_{user_id}_{preference_key}", 
        value=preference_value
    )
    print(f"已存储用户偏好: {preference_key} = {preference_value}")

# 从长期记忆读取用户偏好
def get_user_preference(user_id, preference_key):
    item = memory_store.get(
        namespace="user_preferences", 
        key=f"user_{user_id}_{preference_key}"
    )
    # 返回值的部分，而不是整个Item对象
    return item.value if item else None

# 获取用户所有偏好
def get_all_user_preferences(user_id):
    """获取指定用户的类型偏好"""
    # 由于InMemoryStore没有直接列出所有键的方法，我们通过已知的模式来模拟
    # 在实际应用中，你可能需要维护一个键的索引
    preferences = {}
    known_keys_patterns = ["weather_preference", "favorite_city"]
    
    for pattern in known_keys_patterns:
        key = f"user_{user_id}_{pattern}"
        item = memory_store.get(namespace="user_preferences", key=key)
        if item:
            preferences[pattern] = item.value
    
    return preferences

# 主要执行函数
async def main():
    # 第一次查询 - 询问天气
    print("=== 第一次查询 ===")
    resp1 = await agent.ainvoke(
        {"messages": [{"role": "user", "content": "北京的天气怎么样？"}]},
        config
    )
    print("响应:", resp1['messages'][-1].content)

    # 存储用户偏好到长期记忆
    store_user_preference("user1", "weather_preference", "温度适中")
    store_user_preference("user1", "favorite_city", "北京")

    # 第二次查询 - 测试短期记忆
    print("\n=== 第二次查询 ===")
    resp2 = await agent.ainvoke(
        {"messages": [{"role": "user", "content": "那上海呢"}]},
        config
    )
    print("响应:", resp2['messages'][-1].content)

    # 第三次查询 - 测试长期记忆
    print("\n=== 第三次查询（测试长期记忆）===")

    # 先从长期记忆中读取用户偏好
    preference = get_user_preference("user1", "weather_preference")
    favorite_city = get_user_preference("user1", "favorite_city")
    
    print(f"从长期记忆中读取的用户偏好: 天气偏好={preference}, 喜欢的城市={favorite_city}")

    resp3 = await agent.ainvoke(
        {"messages": [{"role": "user", "content": f"根据我之前说的偏好（我喜欢{preference}，常去{favorite_city}），推荐一个适合我的城市"}]},
        config
    )
    print("响应:", resp3['messages'][-1].content)

    # 显示所有存储的长期记忆
    print("\n=== 长期记忆内容 ===")
    all_preferences = get_all_user_preferences("user1")
    for key, value in all_preferences.items():
        print(f"{key}: {value}")

    # 第四次查询 - 测试记忆持久性（模拟新的对话会话）
    print("\n=== 第四次查询（新会话测试）===")
    
    # 在新的配置中测试（模拟新会话）
    new_config = {
        "configurable": {
            "thread_id": "2"  # 新的会话ID
        }
    }
    
    # 即使在新会话中，也能读取长期记忆
    remembered_preference = get_user_preference("user1", "weather_preference")
    print(f"新会话中读取的长期记忆 - 天气偏好: {remembered_preference}")
    
    resp4 = await agent.ainvoke(
        {"messages": [{"role": "user", "content": f"我还记得我喜欢{remembered_preference}的天气，现在杭州的天气怎么样？"}]},
        new_config
    )
    print("响应:", resp4['messages'][-1].content)

# 运行主函数
if __name__ == "__main__":
    asyncio.run(main())