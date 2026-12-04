# 自托管运行步骤

一台腾讯云 Lighthouse（Ubuntu 24.04）只跑这一套。域名在 Cloudflare 用灰云，只做 DNS。证书由 Caddy 自动签。

命令都在仓库根目录执行。示例里的用户名、库名、密码和 `deploy/.env.example` 的占位符一致。你改过 `.env` 的话，命令里的 `gojo` 一起改。

每条 `docker compose` 都带 `--project-directory deploy`。这样不管当前目录在哪，都会读 `deploy/.env` 里的 `SITE_DOMAIN`。

容器都不设时区，保持 UTC。不要自己加 `TZ`。web 只跑一个进程即可，后台任务由 worker 容器负责，worker 只能开一个。也不要换成 gunicorn。

## 1. 首次部署

安全组放行 80 和 443。然后：

```bash
git clone https://github.com/unreval/gojo_pub.git
cd gojo_pub
cp deploy/.env.example deploy/.env
```

编辑 `deploy/.env`，把 `change-me`、`SITE_DOMAIN` 和要用的 key 填上。`SITE_DOMAIN` 只写主机名。

```bash
docker compose --project-directory deploy -f deploy/docker-compose.yml up -d --build
```

看是否起来：

```bash
docker compose --project-directory deploy -f deploy/docker-compose.yml ps
docker compose --project-directory deploy -f deploy/docker-compose.yml logs worker --tail 100
```

在 `worker` 的日志里应有这三行，且没有报错。`app` 的日志里不应出现这三行：

- `[diary_scheduler] 日记常驻排程已启动`
- `[proactive] 主动排程已启动`
- `[memory_jobs] worker 已启动`

浏览器或本机执行（把域名换成 `SITE_DOMAIN`）：

```bash
curl https://你的域名/health
```

应返回 `"status": "ok"`。

## 2. 从 Zeabur 迁数据

顺序不要换。先让 Zeabur 不再往库里写，再导出。

1. 停掉 Zeabur 上的 app 服务。数据库服务不要停。
2. 在 Zeabur 的数据库里执行下面两句，把结果记下来：

```sql
SELECT version();
SHOW timezone;
```

3. 在新服务器上导出。`<连接串>` 换成 Zeabur 数据库的连接串，两边的引号留着。这是二进制文件，不要用编辑器打开。

```bash
docker run --rm postgres:18-alpine pg_dump "<连接串>" -Fc > gojo.dump
```

18 的客户端可以导出更老的库。

4. 只启动数据库，等健康检查通过再继续：

```bash
docker compose --project-directory deploy -f deploy/docker-compose.yml up -d --wait db
```

5. 导入：

```bash
docker compose --project-directory deploy -f deploy/docker-compose.yml exec -T db pg_restore --no-owner --no-acl -U gojo -d gojo < gojo.dump
```

`pg_restore` 碰到无害警告时退出码也可能不是 0。先看输出，再做下一步的行数对照。

6. 新旧两边各跑一次精确行数，再看新库的时区。Zeabur 用它自己的 SQL 窗口。新库用：

```bash
docker compose --project-directory deploy -f deploy/docker-compose.yml exec -T db psql -U gojo -d gojo -c "SHOW timezone;"
docker compose --project-directory deploy -f deploy/docker-compose.yml exec -T db psql -U gojo -d gojo -c "SELECT c.relname AS table_name, (xpath('/row/n/text()', query_to_xml(format('SELECT count(*) AS n FROM %I', c.relname), false, true, '')))[1]::text::bigint AS rows FROM pg_class c JOIN pg_namespace ns ON ns.oid = c.relnamespace WHERE ns.nspname = 'public' AND c.relkind = 'r' ORDER BY 1;"
```

同一条 `query_to_xml` 语句也拿到 Zeabur 上执行。表名和行数要一致。

新库的 `SHOW timezone;` 应是 `UTC` 或 `Etc/UTC`。如果 Zeabur 记下来的不是 UTC，先不要启动 app，把两边的结果留下来再决定。`TIMESTAMP` 列不带时区，会话时区不同，新写入的 `CURRENT_TIMESTAMP` 会和旧数据差几个小时。

行数一致、时区也没问题之后，再启动全部：

```bash
docker compose --project-directory deploy -f deploy/docker-compose.yml up -d --build
```

app 启动时会把 `long_memory.content` 里以「用户」开头的文字替换成「她」。行数不变，正文会变。这是现有启动代码做的，不是导入损坏。

## 3. 日常更新

```bash
git pull
docker compose --project-directory deploy -f deploy/docker-compose.yml up -d --build app worker
```

`--build` 不能省。省了的话还是旧镜像，拉下来的代码不会进容器。

## 4. 改了 .env 之后

```bash
docker compose --project-directory deploy -f deploy/docker-compose.yml up -d
```

`docker compose restart` 不会重新读取 `.env`。要 `up -d`，让 Compose 按新环境重建容器。

## 5. 查日志和健康

```bash
docker compose --project-directory deploy -f deploy/docker-compose.yml logs app --tail 100
docker compose --project-directory deploy -f deploy/docker-compose.yml logs worker --tail 100
curl https://你的域名/health
```

## 6. 备份与恢复

备份脚本是 `deploy/backup.sh`。它从 `deploy/.env` 读 `POSTGRES_USER` 和 `POSTGRES_DB`，把自定义格式的 dump 写到 `deploy/backups/gojo-YYYYmmdd-HHMM.dump`，并删掉 14 天前的 `.dump`。设置了 `COS_BUCKET` 且机器上有 `coscli` 时，会再上传到 `cos://$COS_BUCKET/gojo-backups/`；没有就跳过。

先建目录，再挂每天凌晨 4 点的 crontab（把路径换成仓库实际位置）：

```bash
mkdir -p deploy/backups
crontab -e
```

```cron
0 4 * * * cd /path/to/gojo_pub && bash deploy/backup.sh >> deploy/backups/backup.log 2>&1
```

每月做一次恢复演练。用一份刚导出的 dump，起一个临时库，对照几张核心表的行数，然后删掉临时容器。`<dump>` 换成 `deploy/backups/` 里的文件名。

```bash
docker run -d --name gojo-restore-drill -e POSTGRES_PASSWORD=restore-drill postgres:18-alpine
docker exec gojo-restore-drill pg_isready -U postgres
docker cp deploy/backups/<dump> gojo-restore-drill:/tmp/gojo.dump
docker exec gojo-restore-drill pg_restore --no-owner --no-acl -U postgres -d postgres /tmp/gojo.dump
```

`pg_restore` 碰到无害警告时退出码也可能不是 0。先看输出，再对行数。线上库和临时库各跑一次：

```bash
docker compose --project-directory deploy -f deploy/docker-compose.yml exec -T db psql -U gojo -d gojo -c "SELECT 'characters' AS t, count(*) FROM characters UNION ALL SELECT 'short_memory', count(*) FROM short_memory UNION ALL SELECT 'long_memory', count(*) FROM long_memory UNION ALL SELECT 'character_memory', count(*) FROM character_memory UNION ALL SELECT 'tasks', count(*) FROM tasks ORDER BY 1;"
docker exec gojo-restore-drill psql -U postgres -d postgres -c "SELECT 'characters' AS t, count(*) FROM characters UNION ALL SELECT 'short_memory', count(*) FROM short_memory UNION ALL SELECT 'long_memory', count(*) FROM long_memory UNION ALL SELECT 'character_memory', count(*) FROM character_memory UNION ALL SELECT 'tasks', count(*) FROM tasks ORDER BY 1;"
```

表名和行数一致就可以拆掉临时容器：

```bash
docker rm -f gojo-restore-drill
```

## 7. P1 登录、管理员和旧数据

P1-A 和 P1-B 要一起部署。迁移脚本跑完之前不要把 `REGISTRATION_MODE` 开成 `open`，也不要对外发邀请码。现在没有外部用户，唯一的旧客户端是作者自己的手机。

`JWT_SECRET` 和 `AUTH_CODE_PEPPER` 用下面的命令各生成一串，写进 `deploy/.env`。短于 32 字节时，app 和 worker 都会拒绝启动。

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

第一次把作者账号绑成管理员：先把 `REGISTRATION_MODE` 临时改成 `allowlist`，`REGISTRATION_ALLOWLIST` 只写 `ADMIN_EMAIL`，`ADMIN_LEGACY_USER_ID` 写作者的旧 id。用这个邮箱登录一次。`admin_bootstrap` 写入之后，这两个环境变量就不再起作用，再改也不会重新认领。然后把 `REGISTRATION_MODE` 改回 `invite`。`invite` 模式下，还没有邀请码时新用户登不进去，所以不要指望第一次绑定能走邀请码。

`BACKGROUND_JOBS_ENABLED` 默认是 0。确认下面的迁移之后，再手动改成 1。

`'default'` 名下的数据先不要归到任何人。停掉 app 和 worker，做当天备份，再 dry-run。看每张表的行数、最早和最晚时间、内容前 40 字，以及角色 id 和名字。确认是自己的数据之后才 `--apply`。拿不准就 `--discard`：导出 JSON 再删除，不归到任何账号。

```bash
docker compose --project-directory deploy -f deploy/docker-compose.yml stop app worker
bash deploy/backup.sh
docker compose --project-directory deploy -f deploy/docker-compose.yml run --rm --no-deps app python scripts/migrate_default_user.py
# 核对输出之后，二选一：
# docker compose ... run --rm --no-deps app python scripts/migrate_default_user.py --apply
# docker compose ... run --rm --no-deps app python scripts/migrate_default_user.py --discard
docker compose --project-directory deploy -f deploy/docker-compose.yml up -d app worker
```

脚本发现还有其他数据库连接、没有当天备份、或管理员还没登录绑定过，都会直接退出。唯一约束冲突会整笔回滚。

