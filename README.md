# AgentOrchestrator

基于 LangGraph 的多智能体 AI 助手，具备任务路由、人工确认、记忆管理和 RAG 能力。

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue)](https://www.python.org/)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.1%2B-green)](https://langchain-ai.github.io/langgraph/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## 项目简介

AgentOrchestrator 是一个生产级的多智能体 AI 系统，采用 **Supervisor 协调模式**，能够智能识别用户意图并路由到专业 Agent 处理。系统支持人工介入确认、长期/短期记忆管理、以及基于 RAG 的知识检索。

### 核心设计理念

- **可解释性**：每个决策点都可通过人工确认进行审核
- **可扩展性**：新 Agent 可通过简单配置加入系统
- **可靠性**：内置记忆系统和错误处理机制
- **人机协作**：关键决策点支持人工介入

---

## 系统架构

```mermaid
graph TB
    subgraph "用户交互层"
        User[👤 用户输入]
        UI[Gradio Web UI / CLI]
    end
    
    subgraph "LangGraph 核心"
        START([START])
        END([END])
        
        subgraph "Supervisor 协调器"
            SN[supervisor_node<br/>意图分类与路由]
            RF{routing_func<br/>条件路由}
            HITL[Human-in-the-loop<br/>人工确认机制]
        end
        
        subgraph "专业 Agent 集群"
            JN[joke_node<br/>笑话生成]
            RN[rag_node<br/>知识库问答]
            WN[weather_node<br/>天气查询]
            CN[chatbot_node<br/>工具调用]
            ON[other_node<br/>通用对话]
        end
    end
    
    subgraph "记忆与存储"
        STM[短期记忆<br/>最近6条消息]
        LTM[长期记忆<br/>InMemoryStore]
        Redis[(Redis<br/>向量数据库)]
    end
    
    subgraph "外部服务"
        LLM[通义千问 / OpenAI]
        MCP[MCP Server<br/>工具服务]
    end
    
    User --> UI --> START --> SN
    SN --> HITL
    HITL --> SN
    SN --> RF
    
    RF -->|joke| JN
    RF -->|rag| RN
    RF -->|weather| WN
    RF -->|chatbot| CN
    RF -->|other| ON
    RF -->|done| END
    
    JN --> SN
    RN --> SN
    WN --> SN
    CN --> SN
    ON --> SN
    
    SN -.->|自动注入| STM
    SN -.->|自动注入| LTM
    JN -.->|自动注入| STM
    JN -.->|自动注入| LTM
    
    RN -.-> Redis
    WN -.-> MCP
    CN -.-> MCP
    
    SN -.-> LLM
    JN -.-> LLM
    RN -.-> LLM
    WN -.-> LLM
    ON -.-> LLM
    
    style SN fill:#f9f,stroke:#333,stroke-width:2px
    style END fill:#f96,stroke:#333,stroke-width:2px
    style HITL fill:#bbf,stroke:#333,stroke-width:2px
```

---

## 主要特性

### 1. 多 Agent 架构
- **Supervisor 路由**：基于 LLM 的意图识别，自动分配任务到专业 Agent
- **人工确认机制**：关键决策点支持人工介入，确保系统可控性
- **条件路由**：根据任务类型动态选择执行路径

### 2. 记忆系统
- **短期记忆**：保留最近 6 条对话，支持多轮上下文理解
- **长期记忆**：基于 InMemoryStore 的持久化存储
- **记忆检索**：支持语义搜索相关历史记忆
- **记忆类型**：preference（偏好）、personal（个人信息）、important（重要信息）

### 3. RAG 知识检索
- **向量数据库**：Redis 作为向量存储后端
- **文本嵌入**：DashScope Embeddings
- **上下文增强**：检索结果自动注入 Prompt

### 4. 工具调用
- **MCP 客户端**：支持多服务器 MCP 工具调用
- **工具集成**：天气查询、路线规划、联网搜索等

### 5. 版本迭代

| 版本 | 核心改进 | 解决的问题 |
|------|---------|-----------|
| **v1** | 基础多 Agent 架构 | 任务分类与路由 |
| **v2** | Human-in-the-loop 机制 | 人工确认与干预 |
| **v3** | 记忆系统 + RAG | 个性化对话 + 知识增强 |
| **test_v3** | 增强记忆系统 | 语义搜索 + 重要性评分 |

---

## 快速开始

### 环境要求

- Python 3.10+
- Redis 6.0+（可选，用于 RAG）
- OpenAI API Key 或 通义千问 API Key

### 安装

```bash
# 克隆仓库
git clone https://github.com/yourusername/AgentOrchestrator.git
cd AgentOrchestrator

# 创建虚拟环境
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# 或 .venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt
```

### 配置

```bash
# 复制配置文件
cp config/example.env config/.env

# 编辑 .env 文件，填入你的 API Key
# DASHSCOPE_API_KEY=your_key_here
# OPENAI_API_KEY=your_key_here  # 可选
```

### 运行

```bash
# 命令行版本（推荐）
python PersonalAsistant_v2.py

# 带记忆功能版本
python PersonalAsistant_v3.py

# Web UI 版本
python Multi_Agent_Server.py
```

---

## 使用示例

### 场景 1：基础对话

```
👤 请输入您的问题: 讲个笑话

🤖 AI分类为: joke
   输入 yes 确认，输入 new 提出新问题，或直接输入正确节点名称: ['joke', 'rag', 'weather', 'chatbot', 'other']
👤 您的输入: yes
>>> joke_node
🤖 AI: 有一天，小明问小红...（笑话内容）

👤 请输入您的问题: 
```

### 场景 2：切换问题

```
👤 请输入您的问题: 讲个笑话
🤖 AI分类为: joke
👤 您的输入: new
🤖 请输入新问题:
👤 您的输入: 成都天气如何？
🤖 AI分类为: weather
👤 您的输入: yes
>>> weather_node
🤖 AI: 成都今日天气多云，温度 18-25°C...
```

### 场景 3：知识问答（RAG）

```
👤 请输入您的问题: 企业所得税怎么计算？
🤖 AI分类为: rag
👤 您的输入: yes
>>> rag_node
📚 检索相关文档...
🤖 AI: 根据《企业所得税法》规定...
```

---

## 项目结构

```
AgentOrchestrator/
├── README.md                      # 项目说明
├── LICENSE                        # 许可证
├── requirements.txt               # 依赖列表
├── .gitignore                     # Git忽略文件
│
├── src/                           # 源代码
│   ├── PersonalAsistant_v1.py    # v1: 基础架构
│   ├── PersonalAsistant_v2.py    # v2: 人工确认机制
│   ├── PersonalAsistant_v3.py    # v3: 记忆系统
│   ├── test_v3.py                # v3增强: 语义搜索记忆
│   └── Multi_Agent_Server.py     # Web UI版本
│
├── config/                        # 配置
│   ├── load_key.py               # 密钥加载
│   └── example.env               # 环境变量示例
│
├── mcp/                          # MCP工具服务
│   ├── tools_server.py
│   └── mcp_client.py
│
├── Memory/                       # 记忆系统
│   ├── Memory_store.py
│   ├── Memory_langmem.py
│   └── Memory_checkpointer.py
│
├── rag/                          # RAG检索
│   ├── rag_search.py
│   └── rag_Loader.py
│
├── human_in_the_loop/           # 人机交互
│   ├── Command.py
│   ├── interrupt_1.py
│   └── interrupt_2.py
│
├── langgraph/                   # LangGraph学习示例
│   ├── test_01.py ~ test_08.py
│
└── docs/                        # 文档
    ├── architecture.md          # 架构设计
    └── CHANGELOG.md             # 版本记录
```

---

## 技术栈

| 技术 | 用途 |
|------|------|
| **LangGraph** | Agent 编排与状态管理 |
| **LangChain** | LLM 调用与工具集成 |
| **OpenAI API / 通义千问** | 大语言模型 |
| **Redis** | 向量数据库与缓存 |
| **DashScope Embeddings** | 文本向量嵌入 |
| **Gradio** | Web UI 界面 |
| **MCP** | 工具调用协议 |
| **GitHub Actions** | CI/CD（可选） |

---

## 核心概念

### 1. State（状态）

```python
class State(TypedDict):
    messages: Annotated[List[AnyMessage], add]  # 对话历史
    type: str                                    # 当前任务类型
    ai_classification: str                       # AI分类结果
    memory_context: str                          # 记忆上下文
```

### 2. 节点（Nodes）

- **supervisor_node**: 意图识别与任务分发
- **joke_node**: 笑话生成
- **rag_node**: 基于检索的问答
- **weather_node**: 天气查询（MCP工具）
- **chatbot_node**: 通用工具调用
- **other_node**: 通用对话

### 3. 边（Edges）

- **条件边**: 根据 `type` 字段路由到不同 Agent
- **普通边**: Agent 执行完成后返回 Supervisor

---

## 进阶功能

### 自定义 Agent

```python
def custom_node(state: State):
    # 实现你的逻辑
    response = process(state["messages"][-1].content)
    return {"messages": [AIMessage(content=response)], "type": "custom"}

# 添加到图
builder.add_node("custom_node", custom_node)
builder.add_conditional_edges("supervisor_node", routing_func, 
                              [..., "custom_node"])
```

### 记忆增强

```python
from Memory.Memory_store import MemoryManager

memory_manager = MemoryManager(store)
memory_manager.store_memory(user_id, content, memory_type="preference")
memories = memory_manager.get_relevant_memories(user_id, query)
```

---

## 路线图

- [x] v1: 基础多 Agent 架构
- [x] v2: Human-in-the-loop 机制
- [x] v3: 记忆系统与 RAG
- [ ] v4: LoRA 微调本地模型
- [ ] v5: 多模态支持（图文理解）
- [ ] v6: 分布式部署（K8s）
- [ ] v7: 可视化 Agent 编排界面

---

## 贡献指南

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 创建 Pull Request

---

## 许可证

本项目采用 [MIT](LICENSE) 许可证。

---

## 联系方式

- 作者: [Your Name]
- Email: [your.email@example.com]
- 项目主页: https://github.com/yourusername/AgentOrchestrator

---

## 致谢

- [LangGraph](https://langchain-ai.github.io/langgraph/) - Agent 编排框架
- [LangChain](https://www.langchain.com/) - LLM 应用开发框架
- [通义千问](https://tongyi.aliyun.com/) - 中文大语言模型

---

**⭐ 如果这个项目对你有帮助，请给个 Star！**
