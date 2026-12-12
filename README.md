# Gojo Simple

可自定义人设的 AI 聊天陪伴。手机端是 React Native / Expo，后端是 FastAPI。

## 架构

自托管见 `deploy/docker-compose.yml`，前面是 Caddy：

- **PostgreSQL 18** 存全部数据。
- **app** 只接请求（`RUN_BACKGROUND_JOBS=0`）。限流记在这个进程的内存里。Dockerfile 里 uvicorn 是 `--workers 1`。换成共享存储之前不能开多个 Web 进程，也不要设置 `WEB_CONCURRENCY`。共享存储可以直接用 PostgreSQL，不一定要上 Redis。正式开放注册前必须做。
- **worker** 只能有一个，跑日记、主动消息和 memory_jobs。
- **Caddy** 反代到 app，固定地址 `172.30.0.2`。后端只相信这一跳送来的 `X-Forwarded-For`。`/chat/stream` 是 SSE，`text/event-stream` 不压缩，响应会马上转发。app 和数据库都不映射端口，只能从 Caddy 的 80/443 进来。以后如果在 Caddy 前面再加 CDN，要在 Caddy 里配置 `trusted_proxies`，否则后端会把 CDN 的地址当成客户端。

公开版域名示例是 `core.dreamlightgj.com`。部署步骤在 `deploy/RUNBOOK.md`。

本地起后端（和镜像一样，在 `backend/` 里启动，才能 import 同目录模块）：

```bash
pip install -r requirements.txt
# 填 key。本地把 DATABASE_URL 指到本机 Postgres；容器用 deploy/.env.example。
cd backend
python gojo_server.py
```

`GET /health` 返回 `{"ok": true}`。

App：

```bash
cd app
npm install
npx expo start
```

App 默认连 `https://core.dreamlightgj.com`，也可以用 `EXPO_PUBLIC_API_URL` 换掉。连自己的电脑时，在登录页的「高级」或设置里改后端地址。

## 环境变量

App 设置页写入数据库后会盖过同名环境变量。完整列表在 `deploy/.env.example`。

| 变量 | 说明 | 默认 |
|---|---|---|
| `LLM_PROVIDER` | `claude` 或 `deepseek` | `claude` |
| `ANTHROPIC_KEY` | Claude 或中转的 key。图片接口认这个名字 | 空 |
| `DEEPSEEK_KEY` | DeepSeek 或中转的 key | 空 |
| `MODEL_MAIN` | 角色主对话 | `claude-opus-4-6` |
| `MODEL_JP_AUX` | 日语辅助（点评、留言反应） | `claude-haiku-4-5-20251001` |
| `MODEL_CN_AUX` | 中文辅助（日记、记忆） | `claude-haiku-4-5-20251001` |
| `FISH_KEY` | Fish 语音。空则不合成 | 空 |
| `FISH_CONCURRENCY` | 同时在途的 Fish 请求数，按套餐上限填 | `4` |
| `WEB_THREADS` | 网页进程线程池。同时进行的长回复超过这个数会排队 | `100` |
| `DATABASE_URL` | PostgreSQL 连接串 | 空 |
| `USE_RAG` | `1` 才做向量检索 | `0` |

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 健康检查 |
| POST | `/chat/text` | 发消息。`"tts": false` 时不等语音 |
| POST | `/chat/stream` | SSE。气泡生成完立即推送，语音并行后再逐条推送 |
| POST | `/chat/image` | 图片或视频帧 |
| POST | `/chat/proactive` | 主动开口 |
| POST | `/tts/resynth` | 补合成某一句 |
| * | `/characters`、`/character_memory` | 角色和背景记忆 |
| GET | `/characters_all` | 日记列表用的角色卡片 |
| GET | `/stats` | 陪伴天数 |
| * | `/memories`、`/long_memory`、`/bond_memory` | 短期、长期、羁绊记忆 |
| * | `/diary/*` | 用户日记、角色日记、留言 |
| * | `/tasks` | 日程 |
| * | `/accounts`、`/accounting/*` | 记账 |
| GET/PUT | `/settings` | App 里的 key、模型和 provider |
| GET | `/config/status` | 只报告配没配，不返回密钥 |

聊天要带登录令牌。body 里的 `user_id` 还会被旧客户端带上，但服务器不看它。`/chat/stream` 的事件格式写在 `backend/route_chat.py` 的 `_stream_turn` 注释里。

## 账号与安全

注册要邀请码。令牌放在本机安全存储里，只加在配置好的后端地址上。登录页默认用上面的地址，服务器地址收在「高级」里。设置页显示用户名，可以退出登录。模型地址只允许白名单里的 https 域名。`ENABLE_DOCS` 不是 `1` 时没有 `/docs`。权限表在 `docs/SECURITY_MATRIX.md`，首次上线和回滚在 `docs/DEPLOY.md`。

管理员命令（在 `backend/` 下，和 `main.py` 一样能 import 到模块）：

```bash
python admin.py create-admin --username admin
python admin.py invite --uses 5 --days 14 --note 内测
```

## 测试

本机一次性 Postgres，和 CI 一样，库名必须是 `postgres`：

```bash
pip install -r requirements.txt -r tests/requirements.txt
TEST_POSTGRES_ADMIN_DSN=postgresql://postgres@127.0.0.1:5432/postgres pytest -q
```
