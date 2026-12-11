# 首次上线与回滚

这一版用全新的空数据库。中间提交不能部署，从 S9 这次提交开始才可以。

## 第一次上线

1. 在新服务器上部署这份代码，准备 `deploy/.env`（从 `deploy/.env.example` 复制）。确认 app 容器没有映射到宿主机端口，外面只能进 Caddy。
2. `docker compose up -d`。Postgres 是空的，启动时会自己建表。
3. 进 app 容器建管理员。密码只打印一次：

   ```bash
   docker compose exec app python admin.py create-admin --username admin
   ```

4. 用新 App 登录这个管理员。走一遍聊天、记忆和日记，确认回复里只有自己的内容。
5. 生成邀请码，明文只出现这一次，发给内测用户：

   ```bash
   docker compose exec app python admin.py invite --uses 5 --days 14 --note 内测
   ```

如果这套 key 曾经在不登录就能改的 `/settings` 上公开跑过（例如旧的 Zeabur），上线前先把 Anthropic、DeepSeek / OpenRouter、Fish、Embedding 的 key 全部换成新的。

## 每天的备份

已经有每日备份。脚本是 `deploy/backup.sh`，说明在 `deploy/RUNBOOK.md` 的「备份与恢复」。它把 dump 写到 `deploy/backups/`，删掉 14 天前的文件。设了 `COS_BUCKET` 并且机器上有 `coscli` 时，会再上传一份。

## 出了问题

先让 Caddy 进入维护，再查原因。把 `deploy/Caddyfile` 里这个站点的 `reverse_proxy` 整段换成：

```caddy
respond "维护中" 503
```

然后 `docker compose exec caddy caddy reload --config /etc/caddy/Caddyfile`。外面只会看到 503，请求不再进到 app。查完把 `reverse_proxy` 改回去，再 reload 一次。

不要在还对外服务的时候改库或轮换 key。维护页挡住流量之后再处理。
