# 安心保智能保险顾问｜Agent 面试实战参考项目

基于 FastAPI、LangChain 和 LangGraph 的保险条款问答与方案推荐项目。Agent 可以查询候选产品、检索条款和保存推荐方案。条款检索使用 Milvus 与 PostgreSQL，前端通过 SSE 接收对话内容。

## 为什么值得看

- **一个能跑通的 Agent 场景**。从产品查询到条款检索，再到推荐方案入库，覆盖工具调用、多轮状态、RAG 和流式交互。可以沿着一个问题把前端、模型、工具和数据库串起来。
- **有具体的面试案例**。例如用户问「星相守 2 号保证续保多久」，系统如何发现有两个版本、记住待确认的候选，以及为什么确认后应由后端决定查询用哪个产品 ID。这个案例适合讨论工具参数校验、会话状态和混合检索的边界。
- **有可重复验证的结果**。可以在两个独立会话同时问众安和星相守，也可以在同一会话切换产品后问「那这款呢」。这些场景能演示如何区分产品检索失败、选错产品与会话上下文的影响。

如果这个项目帮你准备 Agent 面试、理解 RAG，或搭建自己的应用，欢迎点个 ⭐ Star，方便以后回看。

## 本次更新

| 改动 | 已验证的行为 |
| --- | --- |
| 产品名称匹配 | 后端用商品库确认产品 ID。名称匹配到多个候选时等待确认，查询使用已确认的 ID。 |
| 多轮版本确认 | 用户先问系列、再补版本时，可以接着回答原问题。使用完整名称切换产品后，条款查询跟随新产品。 |
| 并发和会话切换回归 | 复测了独立会话并发、同会话切换和省略产品名的追问。流式回答与保存的会话历史一致。 |
| 会话重命名修复 | 路由分别传入用户 ID 和会话 ID，解决 PostgreSQL 类型不匹配错误。已验证标题保存后可重新读取。 |

演示账号的方案生成和入库已通过测试。此仓库当前的 FastAPI 服务尚未注册方案详情和标记已投保接口，理赔与转人工也仍是入口提示。回归结果对应已测试的用例。

## 项目由来

安心保智能保险顾问是我在 2026 年 10 月至 12 月整理的大模型应用开发实践项目。项目选取保险条款问答和方案推荐场景，将多轮对话、工具调用和条款检索串联起来。[Gitee 上的项目版本](https://gitee.com/yzq-java/hm-insurance)是本仓库的发布来源。

## 我的实践与输出

- **Agent 工作流与工具接入**：实践使用 LangGraph 结合上一轮回复和工作流状态识别意图，串联候选产品查询、保险条款检索和推荐方案保存。
- **条款入库与检索**：实践使用 MinerU 解析条款 PDF，按章节构建父子分块，分别存入 PostgreSQL 和 Milvus。检索时按产品 ID 过滤，结合向量与 BM25 检索和重排，再回查父块，为回答提供条款上下文。
- **多轮对话与前后端联调**：通过 FastAPI SSE 向 React 前端流式返回回复，使用 PostgreSQL 保存会话检查点，支持历史消息查询。
- **发布整理**：整理服务端、前端和 Docker Compose 配置，并提供环境变量示例、数据库初始化脚本和本地运行说明。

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
