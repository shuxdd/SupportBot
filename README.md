# 电商客服智能 Agent 系统

基于通义千问（Qwen）的多 Agent 编排客服系统，支持订单全生命周期管理、商品检索、售后工单、知识库问答和情绪感知响应。

## 系统架构

```mermaid
graph TB
    subgraph Frontend["前端 (原生 HTML/JS)"]
        Login["登录页"]
        Chat["聊天页"]
        NotifBar["通知条"]
    end

    subgraph API["FastAPI 路由层"]
        REST["REST API"]
        WS["WebSocket 流式"]
    end

    subgraph Orchestrator["Agent 编排层"]
        Planner["Planner<br/>意图识别 + 情绪检测<br/>多候选投票"]
        Router{"意图分发"}
        OrderAgent["Order Agent<br/>订单/商品/付款"]
        TicketAgent["Ticket Agent<br/>售后工单"]
        PolicyAgent["Policy Agent<br/>政策问答"]
        GeneralAgent["General Agent<br/>通用对话"]
    end

    subgraph Tools["MCP 工具层 (12个工具)"]
        T1["get_customer_orders"]
        T2["create_order"]
        T3["update_order"]
        T4["cancel_order"]
        T5["confirm_payment"]
        T6["search_products"]
        T7["get_product_details"]
        T8["track_shipment"]
        T9["get_customer_tickets"]
        T10["get_customer_profile"]
        T11["search_knowledge_base"]
        T12["transfer_to_human"]
    end

    subgraph Services["业务服务层"]
        OS["order_service"]
        TS["ticket_service"]
        PS["product_service"]
        CS["customer_service"]
        KS["knowledge_base_service"]
        NS["notification_service"]
        MS["memory_service"]
    end

    subgraph Data["数据层"]
        PG[(PostgreSQL)]
        FAISS[(FAISS 向量库)]
        Emb["Embedding<br/>text-embedding-v3"]
    end

    subgraph LLM["LLM 服务 (DashScope)"]
        Qwen["Qwen 文本/图文"]
        TTS["CosyVoice 语音"]
    end

    Login --> REST
    Chat --> WS
    REST --> Orchestrator
    WS --> Orchestrator

    Planner --> Router
    Router --> OrderAgent
    Router --> TicketAgent
    Router --> PolicyAgent
    Router --> GeneralAgent

    OrderAgent --> Tools
    TicketAgent --> Tools
    PolicyAgent --> T11
    PolicyAgent --> T12

    Tools --> Services
    Services --> PG
    T11 --> FAISS
    FAISS --> Emb

    Orchestrator --> Qwen
    Qwen --> Orchestrator
    Chat -.-> TTS

    NS --> NotifBar
    MS --> PG
```

## 核心功能

| 功能 | 说明 |
|------|------|
| 多 Agent 编排 | Planner 意图识别 → 子 Agent 分发（订单/售后/政策/通用） |
| 12 个 MCP 工具 | 订单 CRUD、付款确认、商品检索、物流追踪、工单查询、知识库搜索、转人工 |
| 记忆系统 | 短期滑动窗口摘要 + 长期事件提取 + 用户画像 + 3 层记忆衰减 |
| 情绪识别 | 5 级情绪检测（正常/困惑/焦虑/不满/愤怒），融入响应策略 |
| 知识库问答 | FAISS + DashScope Embedding 实现政策文档语义检索 |
| 通知系统 | 订单状态变更、付款确认自动推送通知 |
| 流式输出 | WebSocket 实时返回 Agent 思考过程和工具调用日志 |
| 快速通道 | 简单查询（问候/感谢等）跳过规划和工具决策，直接流式输出 |
| 容错机制 | LLM 请求限流、熔断自动恢复、模型动态降级，保障服务高可用 |
| 图片理解 | 支持上传图片进行图文问答 |
| 语音播报 | CosyVoice TTS，支持多种音色 |

## 技术栈

- **后端**: FastAPI + SQLAlchemy + psycopg3
- **数据库**: PostgreSQL 17 (Docker)
- **LLM**: 通义千问 (DashScope OpenAI 兼容接口)
- **向量库**: FAISS (内存)
- **Embedding**: text-embedding-v3 (DashScope)
- **TTS**: CosyVoice (DashScope)
- **前端**: 原生 HTML/CSS/JS，无框架

## 快速启动

### 1. 环境准备

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. 配置环境变量

创建 `.env` 文件：

```bash
QWEN_API_KEY="你的 DashScope API Key"
QWEN_MODEL="qwen-vl-plus-latest"
QWEN_TTS_MODEL="cosyvoice-v3-flash"
QWEN_TTS_VOICE="longanyang"
QWEN_EMBEDDING_MODEL="text-embedding-v3"
QWEN_EMBEDDING_DIMENSIONS="1024"

# 容错配置（可选）
QWEN_FALLBACK_MODELS="qwen-plus,qwen-turbo"
LLM_MAX_CONCURRENT=10
LLM_CIRCUIT_BREAKER_THRESHOLD=5
LLM_CIRCUIT_BREAKER_COOLDOWN=60
```

### 3. 启动数据库

```bash
docker compose up -d
```

### 4. 导入演示数据

```bash
# Windows 需要先设置编码
$env:PGCLIENTENCODING="UTF8"
psql -U agent -d customer_service -h localhost -p 5433 -f scripts/seed_demo_data.sql
```

### 5. 启动服务

```bash
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

访问：
- 前端页面: `http://localhost:8000/login`
- API 文档: `http://localhost:8000/docs`

## 演示账号

所有账号密码均为 `123456`：

| 编号 | 姓名 | 会员等级 |
|------|------|----------|
| C0001 | 张伟 | 金卡 |
| C0002 | 李娜 | 普通 |
| C0003 | 王强 | 钻石 |
| C0004 | 赵敏 | 银卡 |
| C0005 | 陈静 | 金卡 |
| C0006 | 刘洋 | 普通 |
| C0007 | 周婷 | 钻石 |
| C0008 | 孙浩然 | 银卡 |

## 项目结构

```
app/
  api/routes.py              # REST + WebSocket 路由
  db/
    models.py                # SQLAlchemy 模型（10 张表）
    session.py               # 数据库连接
    init_db.py               # 建表 + 列检查
  llm/
    qwen_client.py           # Qwen API 封装
    qwen_mcp_agent.py        # Agent 核心（规划、工具调用、流式输出）
    agent_orchestrator.py    # 编排器（意图分发 + 子 Agent 配置）
    resilience.py            # 容错层（限流/熔断/模型降级）
    qwen_speech_client.py    # TTS 语音合成
  services/
    mcp_tool_service.py      # 12 个 MCP 工具实现
    order_service.py         # 订单 CRUD
    ticket_service.py        # 工单 CRUD
    product_service.py       # 商品 CRUD + 搜索
    customer_service.py      # 客户 CRUD
    knowledge_base_service.py # FAISS 向量检索
    memory_service.py        # 记忆管理（短期/长期/衰减）
    notification_service.py  # 通知管理
    auth_service.py          # JWT 认证
  schemas/                   # Pydantic 请求/响应模型
  static/                    # 前端页面（login.html, chat.html）
scripts/
  seed_demo_data.sql         # 演示数据（8 客户、订单、工单、商品、政策文档）
  test_routing_accuracy.py   # 意图路由准确率测试
  test_tool_accuracy.py      # 工具调用正确率测试
  test_ttft.py               # WebSocket 首字延迟测试
  test_ambiguous.py          # 模糊意图测试
docker-compose.yml           # PostgreSQL 容器
requirements.txt             # Python 依赖
```

## 数据库表

| 表名 | 说明 |
|------|------|
| customers | 客户信息 |
| orders | 订单 |
| tickets | 售后工单 |
| products | 商品目录 |
| policy_documents | 政策文档（知识库） |
| conversations | 会话 |
| conversation_memories | 对话记忆 |
| memory_events | 长期关键事件 |
| user_profiles | 用户画像 |
| notifications | 通知记录 |
