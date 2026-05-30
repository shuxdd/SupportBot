# CLAUDE.md

## 项目概述

电商客服智能 Agent 系统。后端 FastAPI + PostgreSQL，前端原生 HTML/JS，LLM 用通义千问（DashScope），知识库用 FAISS 向量检索。

## 技术栈

- **后端**: FastAPI, SQLAlchemy, psycopg3
- **数据库**: PostgreSQL 17 (Docker, 端口 5433)
- **LLM**: Qwen (DashScope OpenAI 兼容接口)
- **向量库**: FAISS (内存)
- **Embedding**: text-embedding-v3 (DashScope)
- **TTS**: CosyVoice (DashScope)
- **前端**: 原生 HTML/CSS/JS，无框架

## 启动方式

```bash
# 启动数据库
docker compose up -d

# 启动后端
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 导入演示数据
psql -U agent -d customer_service -h localhost -p 5433 -f scripts/seed_demo_data.sql
```

## 项目结构

```
app/
  api/routes.py          # 所有 API 路由（REST + WebSocket）
  db/models.py           # SQLAlchemy 模型（8 张表）
  db/session.py          # 数据库连接
  db/init_db.py          # 建表 + 列检查
  llm/qwen_client.py     # Qwen API 封装（complete/complete_stream/complete_with_tools）
  llm/qwen_mcp_agent.py  # Agent 核心（规划、工具调用、流式输出）
  llm/agent_orchestrator.py  # 编排器（意图分发 + 子 Agent 配置）
  services/              # 业务逻辑层（CRUD + 检索）
  static/                # 前端页面（chat.html, login.html, index.html）
  schemas/               # Pydantic 请求/响应模型
scripts/
  seed_demo_data.sql     # 演示数据（4 客户、8 订单、6 工单、9 政策文档）
```

## Git 规范

**每次添加新功能或完成有意义的改动后，必须提交 git。**

提交格式：
```
<类型>: <简短描述>
```

类型：`feat`, `fix`, `refactor`, `docs`, `chore`

示例：
```
feat: 对话历史持久化，页面加载时自动恢复历史对话
fix: 移除 JWT 已验证时的冗余身份验证工具调用
refactor: 移除 check_refund_policy 和 get_policy_detail 工具
```

## 注意事项

- Windows 环境，shell 用 bash 语法
- 数据库驱动是 `psycopg[binary]`（不是 psycopg2，后者有 Windows 编码问题）
- Docker 端口映射 5433:5432（避免与本机 PostgreSQL 冲突）
- 前端无构建工具，直接编辑 static/ 下的文件即可
