from langchain_openai import ChatOpenAI
from config.load_key import load_key

# 初始化LLM
llm = ChatOpenAI(
    model="deepseek-v3.1",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    openai_api_key=load_key('BAILIAN_API_KEY'),
    temperature=0
)