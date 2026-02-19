import os
import sys
from zhipuai import ZhipuAI
from langgraph.prebuilt import create_react_agent
from langgraph.checkpoint.postgres import PostgresSaver
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(parent_dir)
from config.load_key import load_key
ZHIPU_API_KEY = load_key('ZHIPU_API_KEY')

from langchain.tools import tool
from langchain_openai import ChatOpenAI

# 使用@tool装饰器简化工具定义
@tool
def web_search_tool(query: str) -> str:
    """
    使用智普AI进行网页搜索，获取实时信息如天气、新闻、股票等
    
    Args:
        query: 搜索查询语句，例如"明天北京天气怎么样？"
    
    Returns:
        搜索结果的字符串表示
    """
    try:
        print(f"🔍 搜索查询: {query}")
        client = ZhipuAI(api_key=ZHIPU_API_KEY)
        response = client.web_search.web_search(
            search_engine="search_pro",
            search_query=query
        )
        # 简化处理，直接返回响应
        if hasattr(response, 'data') and response.data:
            return f"找到 {len(response.data)} 条结果:\n" + "\n".join([str(item) for item in response.data])
        return f"搜索结果: {str(response)}"
        
    except Exception as e:
        return f"搜索失败: {str(e)}"

def main():
    # 初始化工具
    tools = [web_search_tool]
    DB_URL = 'postgresql://postgres:mysecretpassword@localhost:5432/postgres'
    with PostgresSaver.from_conn_string(DB_URL) as checkpointer:
        #checkpointer.setup()#注意：只有第一次运行时使用
    
        # 初始化LLM
        llm = ChatOpenAI(
            model="qwen3-max",
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            openai_api_key=load_key('BAILIAN_API_KEY')
        )
        
        # 创建代理
        agent = create_react_agent(
            model=llm,
            tools=tools,
            checkpointer=checkpointer
        )
        
        # 测试查询
        print("开始执行查询...")
        config={"configurable": {"thread_id": "test1"}}
        try:
            result = agent.invoke({
                "messages": [("user", "搜索贵州茅台的股价信息")]
            }, config=config)
            
            print("\n代理回复:")
            print(result["messages"][-1].content)
            
        except Exception as e:
            print(f"执行出错: {e}")
            # 打印详细错误信息
            import traceback
            traceback.print_exc()
        '''
        resp = agent.get_state(config=config)
        print('resp',resp)
        '''

if __name__ == "__main__":
    main()