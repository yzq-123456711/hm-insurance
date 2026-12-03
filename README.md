# 安心保智能保险顾问

基于 FastAPI、LangChain 和 LangGraph 的保险条款问答与方案推荐项目。Agent 可以查询候选产品、检索条款和保存推荐方案。条款检索使用 Milvus 与 PostgreSQL，前端通过 SSE 接收对话内容。

| 目录 | 内容 |
| --- | --- |
| `agent-service` | Python 服务、Agent 工具、对话接口、条款入库和检索 |
| `frontend` | React、TypeScript 和 Vite 前端 |
| `deploy` | Docker Compose 基础服务及 PostgreSQL 初始化 SQL |

## 本地启动

需要 Docker Compose、支持 Python 3.14 的 `uv` 和 Node.js/npm。

1. 在 `agent-service` 中复制 `.env.example` 为 `.env`，填写 DeepSeek、DashScope 和 MinerU 的凭据。数据库配置需与 Compose 一致。
2. 复制 `deploy/milvus/user.yaml.example` 为 `deploy/milvus/user.yaml`，在 `credential.dashscope_apikey.apikey` 填写 DashScope 凭据，供 Milvus 重排使用。
3. 在仓库根目录运行 `docker compose -f deploy/docker-compose.yml up -d`，启动 PostgreSQL 和 Milvus 等依赖。
4. 在 `agent-service` 中运行 `uv sync`，然后运行 `uv run python -m app.main`。默认服务地址为 `http://127.0.0.1:8001`。
5. 在 `frontend` 中运行 `npm ci` 和 `npm run dev`。

运行条款问答前，将有权使用的条款 PDF 放在 `agent-service/data/raw/kb/`，文件名与产品表中的 `clause_name` 对应，再在 `agent-service` 运行 `uv run python -m scripts.ingest_rag`。仓库包含源码与本地初始化配置，原始 PDF 和向量数据需在本地准备。
