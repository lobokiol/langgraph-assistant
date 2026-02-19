from langchain_community.embeddings import DashScopeEmbeddings
from langgraph.store.memory import InMemoryStore
import os
import sys

parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
print("parent_dir", parent_dir)
sys.path.append(parent_dir)
from config.load_key import load_key

if not os.environ.get("DASHSCOPE_API_KEY"):
    os.environ["DASHSCOPE_API_KEY"] = load_key("BAILIAN_API_KEY")

embedding_model = DashScopeEmbeddings(model="text-embedding-v1")

# 使用语义搜索索引配置 InMemoryStore
store_with_semantic_search = InMemoryStore(
    index={
        "embed": embedding_model.embed_documents, #嵌入函数，将文本转化为向量的函数
        "dims": 1024, #向量维度
        "fields": ["memory_content"] # 指定哪些字段需要被向量化并建立索引
    }
)
# 数据存储的三种模式：
# 模式1：默认索引（自动向量化）
store_with_semantic_search.put(
    ("user_test1", "food_memories"),
    "memory_1",
    {"memory_content": "我真的很喜欢吃四川火锅"},
)
'''
自动向量化：memory_content 字段自动转换为向量
支持语义搜索：可以通过自然语言查询找到相关内容
存储开销：需要存储原始文本 + 向量数据
'''

# 模式2：显式禁用此条目的索引
store_with_semantic_search.put(
    ("user_test1", "system_metadata"),
    "memory_2",
    {"memory_content": "用户流程已完成。", "status": "completed"},
    index=False, # 禁用此记忆的索引
)
'''
无向量化：完全不生成向量索引
仅支持精确检索：只能通过确切的key来获取
存储开销最小：只存储原始数据
'''

# 保存一个记忆，覆盖默认索引字段并仅索引 "context"
store_with_semantic_search.put(
    ("user_test1", "restaurant_reviews"),
    "memory_3",
    {"memory_content": "环境一般，但味道很好吃。", "context": "对美食街的评论"},
    index=["context"] # 仅索引 "context" 字段
)
'''
选择性索引：只对指定字段进行向量化
灵活控制：可以精确控制哪些字段参与语义搜索
优化存储：避免不必要字段的索引开销
'''

# 语义搜索食物偏好
search_query = "该用户喜欢哪种食物？"
semantic_memory_results = store_with_semantic_search.search(
    ("user_test1", "food_memories"), query=search_query, limit=2
)

print("查询的语义搜索结果：", search_query)
for record in semantic_memory_results:
    print(f"记忆键：{record.key}，相似度评分：{record.score}")
    print(f"记忆内容：{record.value}")
    print("=" * 30)

results= store_with_semantic_search.get(("user_test1", "system_metadata"), "memory_2")
print("精确检索（通过key）:", results)
print("=" * 30)


results = store_with_semantic_search.search(("user_test1", "restaurant_reviews"), 
                       query="美食街", limit=2)
print("通过索引字段搜索能找到", results)