from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.auth import router as auth_router
from app.api.routes import router
from app.db.init_db import init_db
from app.db.session import DATA_DIR
from app.env import load_env_file


load_env_file()
init_db()
STATIC_DIR = Path(__file__).resolve().parent / "static"

openapi_tags = [
    {
        "name": "Auth",
        "description": "客户登录认证和身份获取。",
    },
    {
        "name": "Agent",
        "description": "通过 Qwen 大模型结合内部工具进行客服信息查询。",
    },
    {
        "name": "Customers",
        "description": "客户基础身份信息的创建、读取和更新。",
    },
    {
        "name": "Orders",
        "description": "客户订单信息的创建、读取和更新。",
    },
    {
        "name": "Tickets",
        "description": "客服工单的创建、读取和更新。",
    },
    {
        "name": "Memory",
        "description": "长期记忆偏好配置的查询与更新。",
    },
    {
        "name": "Knowledge",
        "description": "知识库政策文档的搜索与管理。",
    },
]

app = FastAPI(
    title="Customer Service Agent API",
    version="0.1.0",
    description="客户信息、订单和客服工单的数据服务与智能问答。",
    openapi_tags=openapi_tags,
)
app.include_router(auth_router)
app.include_router(router, prefix="/api")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/media", StaticFiles(directory=DATA_DIR), name="media")


@app.get("/", include_in_schema=False)
def read_index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/login", include_in_schema=False)
def read_login_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "login.html")

@app.get("/query", include_in_schema=False)
def read_query_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/chat", include_in_schema=False)
def read_chat_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "chat.html")
