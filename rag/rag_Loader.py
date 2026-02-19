from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.document_loaders import TextLoader
import json
import os
import sys

parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
print("parent_dir", parent_dir)
sys.path.append(parent_dir)

#1、加载并解析文档

# 加载 JSON 文件
with open('rag/rag.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

# 提取 question 和 answer 组成文档
documents = []
for item in data:
    content = f"{item['question']}\n{item['answer']}"
    documents.append(content)
print(len(documents))

# 初始化文本分割器
text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=1000,  # 每个段落的最大字符数
    chunk_overlap=200,  # 段落之间的重叠字符数,通常设置为块大小的 10-20%
    length_function=len, # 计算文本长度的函数
)

# 2、分割文档
segments = text_splitter.create_documents(documents)

# 打印结果
for i, segment in enumerate(segments):
    print(f"Segment {i + 1}:")
    print(segment.page_content)
    print("-" * 50)

'''
DashScopeEmbeddings 是 LangChain 对阿里云通义千问嵌入模型的封装，它需要：
API 密钥：用于认证阿里云 DashScope 服务
端点配置：用于调用嵌入模型 API
因此DashScopeEmbeddings 在初始化时会检查环境变量
'''

from config.load_key import load_key
if not os.environ.get("DASHSCOPE_API_KEY"):
    os.environ["DASHSCOPE_API_KEY"] = load_key("BAILIAN_API_KEY")

from langchain_community.embeddings import DashScopeEmbeddings
embdding_model = DashScopeEmbeddings(model="text-embedding-v1")

#文本向量化
redis_url = "redis://localhost:6379"

from langchain_redis import RedisConfig,RedisVectorStore
config = RedisConfig(
    index_name="rag",
    redis_url=redis_url
)
vector_store = RedisVectorStore(embdding_model,config=config)

# from langchain_community.vectorstores import FAISS

# vector_store = FAISS.from_documents(segments, embdding_model)

print("开始向量化")
vector_store.add_documents(segments)
print("向量化完成")