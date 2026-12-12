"""列出已注册路由，并写出 docs/SECURITY_MATRIX.md。

在仓库根目录运行：python scripts/list_routes.py
业务模块是平铺导入的，这里把 backend 加进 sys.path，和 main.py 一样。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'backend'))

# 方法, 路径, 现在的身份来源, 计划权限, 对象与归属检查
# 计划权限：公开 / 登录 / 管理员 / 管理员或删除凭证
ROWS = [
    ('GET', '/health', '无', '公开', '只返回 {ok: true}'),
    ('POST', '/auth/register', '无', '公开', '邀请码事务：锁行、建用户、used_count+1、发令牌'),
    ('POST', '/auth/login', '无', '公开', '失败一律同一句 401；用户不存在也跑一次 scrypt'),
    ('POST', '/auth/logout', 'Authorization 令牌', '登录', '吊销当前令牌'),
    ('GET', '/auth/me', 'Authorization 令牌', '登录', '返回 id、username、is_admin'),
    ('POST', '/auth/password', 'Authorization 令牌', '登录', 'body 为 old_password、new_password；改密后吊销其他令牌，保留当前'),
    ('GET', '/docs', '无', '公开（S6 起默认关闭）', '框架文档页。ENABLE_DOCS=1 才挂上'),
    ('GET', '/docs/oauth2-redirect', '无', '公开（S6 起默认关闭）', '框架页，随 /docs 关闭'),
    ('GET', '/redoc', '无', '公开（S6 起默认关闭）', '框架文档页，随 /docs 关闭'),
    ('GET', '/openapi.json', '无', '公开（S6 起默认关闭）', '框架 schema，随文档页关闭'),
    ('GET', '/characters', '无', '登录', '只返回 owner_id = 当前用户的角色'),
    ('POST', '/characters', 'Authorization 令牌', '登录', '忽略客户端 id，服务器生成 c_+12hex；owner_id = 当前用户'),
    ('POST', '/characters/{character_id}/delete', 'Authorization 令牌', '登录', 'body.confirm_name 对上角色名后走现有永久删除'),
    ('GET', '/characters/{character_id}', 'path 的角色 id', '登录', 'get_owned_character；不存在或不属于他都 404'),
    ('PUT', '/characters/{character_id}', 'path 的角色 id', '登录', 'UPDATE ... WHERE id AND owner_id'),
    ('DELETE', '/characters/{character_id}', 'path 的角色 id', '登录', '先确认归属，现有接口仍返回 409，真正删除走 POST /characters/{id}/delete'),
    ('DELETE', '/character/{character_id}', 'path 的角色 id', '登录', '与 DELETE /characters/{id} 相同'),
    ('GET', '/character_memory', 'query character_id，缺省默认角色', '登录', 'get_owned_character 后按角色读背景记忆'),
    ('POST', '/character_memory', 'body character_id，缺省默认角色', '登录', 'get_owned_character'),
    ('PUT', '/character_memory/{mem_id}', 'path 的记忆 id', '登录', '记忆所属角色必须属于当前用户，否则 404'),
    ('DELETE', '/character_memory/{mem_id}', 'path 的记忆 id', '登录', '同上'),
    ('POST', '/character_memory/test_recall', 'body character_id', '登录', '只召回当前用户自己的角色'),
    ('GET', '/character-deletion/capabilities', '管理员令牌或 X-Character-Delete-Key', '管理员或删除凭证', '只返回协议版本和服务器 id，不含私人内容'),
    ('POST', '/characters/{character_id}/permanent-deletion', '管理员令牌或 X-Character-Delete-Key', '管理员或删除凭证', '现有全服清除。凭证只留在服务器环境变量'),
    ('GET', '/character-deletions/{operation_id}', '管理员令牌或 X-Character-Delete-Key', '管理员或删除凭证', '只返回这次操作的回执'),
    ('GET', '/characters/{character_id}/deletion-state', 'path 的角色 id', '登录', '角色还在则必须属于当前用户；已删除的墓碑不向其他用户泄露'),
    ('PUT', '/characters/{character_id}/avatar', 'path 的角色 id', '登录', 'get_owned_character'),
    ('DELETE', '/characters/{character_id}/avatar', 'path 的角色 id', '登录', 'get_owned_character'),
    ('POST', '/chat/text', 'body user_id，缺省 default', '登录', '请求线程取 user.id；get_owned_character'),
    ('POST', '/chat/stream', 'body user_id，缺省 default', '登录', 'SSE。请求线程取出 user.id 再交给工作线程，工作线程不读请求'),
    ('POST', '/chat/proactive', 'body user_id，缺省 default', '登录', 'get_owned_character'),
    ('POST', '/chat/image', 'body user_id，缺省 default', '登录', 'get_owned_character；不能看图时在调用模型前返回 400；只收 jpeg/png/webp，重新编码后存文件；image_base64 或 images[] 单张或合计超过 6000000 字符返回 413'),
    ('GET', '/chat/messages', 'query character_id、after_id', '登录', 'get_owned_character；id 大于 after_id，升序，limit 最大 100。图片消息只给 image_url，不给图片字节'),
    ('GET', '/chat/images/{image_id}', 'path 图片 id', '登录', '只返回当前用户自己角色下的文件；别人的或不存在都是 404'),
    ('POST', '/tts/resynth', 'body 里的角色和文本', '登录', 'get_owned_character'),
    ('GET', '/rag/status', '无', '管理员', '只返回系统状态和计数，不返回记忆正文'),
    ('POST', '/rag/backfill', '无', '管理员', '只返回处理计数，不返回其他用户的正文'),
    ('GET', '/diary/char/{character_id}', 'path 角色；query/body user_id', '登录', 'get_owned_character，日记按 user_id + character_id'),
    ('POST', '/diary/char/{diary_id}/comment', 'body user_id', '登录', '评论所属日记必须属于当前用户，WHERE 带 user_id'),
    ('GET', '/diary/user', 'query user_id，缺省 default', '登录', '只读当前用户的日记'),
    ('POST', '/diary/user', 'body user_id', '登录', '写入当前用户'),
    ('PUT', '/diary/user/{diary_id}', 'body/query user_id', '登录', 'UPDATE ... WHERE id AND user_id'),
    ('DELETE', '/diary/user/{diary_id}', 'query user_id', '登录', 'DELETE ... WHERE id AND user_id'),
    ('POST', '/diary/user/{diary_id}/password', 'body user_id', '登录', 'WHERE id AND user_id'),
    ('GET', '/diary/book/{owner}', 'path owner；query user_id', '登录', 'owner 为角色时 get_owned_character；owner 为 user 时只看自己的'),
    ('PUT', '/diary/book/{owner}', 'body user_id', '登录', '同上'),
    ('POST', '/diary/catch_up', 'Authorization 令牌', '管理员', '只作用于管理员自己的角色；没有 character_id 就不写'),
    ('POST', '/diary/char/{character_id}/write_now', 'body/query user_id', '管理员', 'get_owned_character，只写管理员自己的日记'),
    ('POST', '/diary/peek_now', 'body/query user_id', '管理员', '只偷看管理员自己的日记'),
    ('GET', '/memories', 'query user_id，缺省 default', '登录', '只返回当前用户的短期和长期记忆'),
    ('GET', '/stats', 'query user_id，缺省 default', '登录', '只返回当前用户的陪伴天数'),
    ('GET', '/long_memory', 'query user_id', '登录', '当前用户 + 所属角色'),
    ('PUT', '/long_memory/{memory_id}', 'path id；无归属', '登录', 'UPDATE ... WHERE id AND user_id'),
    ('DELETE', '/long_memory/{memory_id}', 'path id；无归属', '登录', 'DELETE ... WHERE id AND user_id'),
    ('GET', '/bond_memory', 'query user_id + character_id', '登录', '当前用户 + get_owned_character'),
    ('PUT', '/bond_memory/{memory_id}', 'path id；无归属', '登录', 'UPDATE ... WHERE id AND user_id'),
    ('DELETE', '/bond_memory/{memory_id}', 'path id；无归属', '登录', 'DELETE ... WHERE id AND user_id'),
    ('GET', '/tasks', 'query user_id，缺省 default', '登录', '只列出当前用户的任务'),
    ('POST', '/tasks', 'body user_id', '登录', '写入当前用户'),
    ('PUT', '/tasks/{task_id}', 'path id；无归属', '登录', 'UPDATE ... WHERE id AND user_id'),
    ('DELETE', '/tasks/{task_id}', 'path id；无归属', '登录', 'DELETE ... WHERE id AND user_id'),
    ('GET', '/accounts', 'query user_id，缺省 default', '登录', '只列出当前用户的账户'),
    ('POST', '/accounts', 'body user_id', '登录', '写入当前用户'),
    ('PUT', '/accounts/{account_id}', 'path id；无归属', '登录', 'UPDATE ... WHERE id AND user_id'),
    ('DELETE', '/accounts/{account_id}', 'path id；无归属', '登录', 'DELETE ... WHERE id AND user_id'),
    ('GET', '/accounting/records', 'query user_id', '登录', '只列出当前用户的流水'),
    ('POST', '/accounting/records', 'body user_id', '登录', '账户必须属于当前用户'),
    ('DELETE', '/accounting/records/{record_id}', 'path id；无归属', '登录', 'DELETE ... WHERE id AND user_id'),
    ('POST', '/accounting/transfer', 'body user_id', '登录', '转出和转入账户都属于当前用户'),
    ('GET', '/accounting/insights', 'query user_id + character_id', '登录', '摘要只用当前用户的账；角色必须属于他'),
    ('POST', '/period/record', 'body user_id，缺省 default', '登录', '写入当前用户'),
    ('GET', '/period/records', 'query user_id', '登录', '只读当前用户'),
    ('DELETE', '/period/record/{record_id}', 'path id；无归属', '登录', 'DELETE ... WHERE id AND user_id'),
    ('GET', '/period/status', 'query user_id', '登录', '只计算当前用户'),
    ('POST', '/push/register', 'body user_id，缺省写死的用户', '登录', '令牌归当前用户。退出时 POST /push/unregister 只删自己的这条'),
    ('POST', '/push/unregister', 'Authorization 令牌', '登录', '只删除当前用户的这一条 push 令牌'),
    ('GET', '/proactive/pending', 'query user_id', '登录', '只拉当前用户的未读消息'),
    ('POST', '/proactive/read', 'body msg_ids', '登录', '只标记属于当前用户的消息'),
    ('POST', '/proactive/report_now', 'body user_id + character_id', '管理员', '只给管理员自己的角色生成'),
    ('GET', '/characters_all', '无', '登录', '只返回自己的角色'),
    ('GET', '/app/config', 'Authorization 令牌', '登录', '只返回 vision 和 tts 两个布尔值，不返回密钥或地址'),
    ('GET', '/config/status', '无', '管理员', '只返回配没配和数据库通不通，不返回密钥和其他用户的数据'),
    ('GET', '/settings', '无', '管理员', '密钥打码，并返回 <KEY>_CONFIGURED'),
    ('PUT', '/settings', '无', '管理员', '打码值不覆盖；*_BASE_URL 空字符串恢复默认，非空必须是 https 且主机在白名单'),
    ('GET', '/courses', 'query user_id', '登录', '只列出当前用户的课'),
    ('POST', '/courses', 'body user_id', '登录', '写入当前用户'),
    ('GET', '/courses/week', 'query user_id', '登录', '只排当前用户的课'),
    ('GET', '/courses/{course_id}', 'path id；无归属', '登录', 'WHERE id AND user_id'),
    ('PUT', '/courses/{course_id}', 'path id；无归属', '登录', 'UPDATE ... WHERE id AND user_id'),
    ('DELETE', '/courses/{course_id}', 'path id；无归属', '登录', 'DELETE ... WHERE id AND user_id'),
    ('POST', '/course/sessions', 'body course_id', '登录', '课必须属于当前用户'),
    ('DELETE', '/course/sessions/{session_id}', 'path id；无归属', '登录', '经 courses.user_id 确认，同一条 SQL 或 JOIN 后按行数 404'),
    ('GET', '/course/exceptions', 'query user_id', '登录', '只读当前用户'),
    ('POST', '/course/exceptions', 'body course_id / user_id', '登录', '课必须属于当前用户'),
    ('DELETE', '/course/exceptions/{exception_id}', 'path id；无归属', '登录', '经 courses.user_id 确认'),
    ('GET', '/course/day-off', 'query user_id', '登录', '只读当前用户'),
    ('POST', '/course/day-off', 'body user_id', '登录', '写入当前用户'),
    ('DELETE', '/course/day-off/{day_off_id}', 'path id；无归属', '登录', 'DELETE ... WHERE id AND user_id'),
]

PLANNED_NEW = []

AUDIT = '''
## 后台入口

这些入口不走 HTTP 令牌。执行前用 `ownership.owner_matches` 确认角色的 `owner_id` 等于任务里的 `user_id`，否则跳过并记一条日志。写日记、主动消息和推送之前还会看 `users.disabled`，停用账号直接跳过。

| 入口 | user_id 从哪来 | character_id 从哪来 | 执行前的核对 |
|---|---|---|---|
| `backend/worker.py` | 自己没有。调用 `init_all()` 和 `start_background_jobs()` | 同上 | 不读私人数据 |
| `diary_scheduler._tick` | 最近 `DIARY_ACTIVE_DAYS` 天 `short_memory` 里的用户 | 同一行的角色。一轮最多写 `DIARY_MAX_PER_TICK` 篇 | 停用或主人对不上就跳过该组合 |
| `diary_scheduler.catch_up` | 管理员自己的用户 id | 请求里的角色；空则不写 | 入口先核对 |
| `diary_engine.generate_char_diary` / `peek_user_diary` | 调用方传入 | 调用方传入 | 入口核对主人，账号停用则返回。写入在 `@character_work` 里 |
| `proactive_scheduler` 承诺 | `proactive_promise` 行上的 `user_id` | 同一行的 `character_id` | `_speak` 核对主人，账号停用则跳过 |
| `proactive_scheduler` 日程提醒 | `tasks` 行上的 `user_id` | `_pick_character_for`：该用户最近一条 `short_memory` 的角色，且 `owner_id` 必须是他；找不到就跳过 | `_speak` 核对主人，账号停用则跳过 |
| `memory_jobs` 私人提取 | 入队时令牌用户 | 入队时的 `character_id` | `_run_job` 核对，对不上标记 `skipped`，不重试。群提取已删除 |
| `route_chat._fire_relationship_update` | 请求线程写入的令牌用户 | 这一轮的 `character_id`。请求里起线程 | 线程入口核对，然后才 `process_turn` |
| `maybe_write_diary_on_event` | 同上 | 同上。`threading.Thread` | 入口核对主人，账号停用则返回 |
| `chat_stream` 的工作线程 | 请求线程把 `user.id` 写进普通字典 | 请求线程先 `get_owned_character`，工作线程只读这份字典 | 不读请求对象 |

## 查询范围审计（S4）

私人数据的读取同时带 `user_id` 和 `character_id`。`character_memory` 只按角色。下面是回复生成链路上实际的 WHERE。

| 模块 | 条件 |
|---|---|
| `user_memory.get_short_memory` / `get_recent_openings` / `get_last_assistant_reply` | `user_id` 且 `character_id` |
| `user_memory.get_long_memory` | `user_id` 且 `character_id IN (本角色, shared)` |
| `user_memory.get_bond_memories` | `user_id` 且 `character_id`，可选 `kind` |
| `smart_recall.two_level_recall` | 事实、羁绊、告知都是 `user_id` 且 `character_id`（事实含 shared 桶）。排序规则没改 |
| `memory_search.search_long_memory` / `search_bond_memory` | 先按 `user_id` 和 `character_id` 取出候选，再只在这些 id 里排序 |
| `characters.retrieve_character_memory` | 只 `character_id` |
| `prompt` 角色定义 | `get_character(character_id)`，不查主人。调用方必须已经核对过归属。找不到就抛错：接口 404，后台任务跳过并记日志 |
| `prompt` 关系阶段 | `build_relation_rules` → `build_state_summary(user_id, character_id)`；表态 `rel_declared_stance` 按这两个字段 |
| `prompt` 经期 | `period_records` 只有 `user_id`，见待决定 8 |
| `prompt` 开场白 / 上一条回复 | `get_recent_openings` / `get_last_assistant_reply` |
| `prompt` 日记线索 | `build_diary_hint(character_id, user_id)`，评论和偷看都带这两个字段 |
| `prompt` 账户 | `accounts.user_id`。这张表没有 `character_id` |
| `prompt` 日程 | `tasks.user_id` 且 `due_date` 非空，只注入临近的几条。这张表没有 `character_id` |
| `prompt` 承诺 | 聊天当时写入 `proactive_promise` 用的是令牌用户和当前角色 |
| `bond_memory` / `rel_*` | 读写都带 `user_id` 和 `character_id`。`process_turn` 在 `@character_work` 里 |
| `diary_engine` / `diary_scheduler` | 日记、偷看、留言按 `character_id` + `user_id`。排程先看账号是否停用，再核对主人 |
| `proactive_scheduler` | `_speak` 先核对主人，账号停用则跳过，再读该用户该角色的短记忆和羁绊 |
| `memory_jobs` | 行上有 `user_id` 和 `character_id`。没有去重键，见待决定 10 |
| `push_notify` | `push_token` 按 `user_id`。发送前 `user_is_active`，停用则不推，令牌行保留。带 `character_id` 时先过删除护栏 |
| `chat_messages` 拉历史 | `WHERE user_id AND character_id AND id > after_id`，先 `get_owned_character`。图片只返回 `/chat/images/{id}`。不进 prompt、召回或主动消息 |
| `chat_images` 取文件 | `WHERE id AND user_id`，再 `get_owned_character`。文件在 `UPLOAD_DIR`，按角色目录分开。别人的图片 404。删角色并提交成功后才删文件 |

角色删除后的写入：`extract_and_save_memory`、`generate_char_diary`、`peek_user_diary`、`maybe_write_diary_on_event`、`process_turn`、`_speak` 都在 `@character_work` 里，连接带上 `gojo.source_characters`，墓碑触发器拦住晚到的 INSERT/UPDATE。另有一条测试：删除过程中私人记忆提取任务回来写 `long_memory`，删完后没有新行。

## 进程内缓存

- `config._cache`：全服 settings，纯配置，可以共用。
- `memory_search._CACHE` / `_MATRIX`：按表缓存向量，键只有行 id，装的是最近 `CACHE_MAX` 条。见待决定 7。检索先筛候选再排序，缓存里的别人的向量不会被当成命中文本返回。
- `user_memory._char_names_cache`：按 `user_id` 分开的角色名，只用作该用户记忆提取的违禁词。
- `ai_client._clients`：按 key 和 base_url 复用的 HTTP 客户端，不含用户正文。
- `capabilities._vision_cache`：OpenRouter 模型能不能看图，缓存 24 小时。只有模型 id 和布尔值，没有用户正文，也没有密钥。查不到或请求失败当作不能看图，失败结果不缓存。
- Anthropic 的 prompt 缓存按内容匹配。不同用户的 system 内容不同，不会串。

## 待决定（说明没覆盖，或和说明冲突）

1. 已决定：维持。`create-admin` 生成随机密码，只在命令输出里打印一次。
2. 已决定：维持。永久删除、回执和 capabilities 接受管理员令牌或删除凭证，二选一。
3. 已决定：维持。角色还在且属于当前用户才返回 `deleted: false`，其余 404。
4. 已决定并实现。日程提醒改用该用户最近一条 `short_memory` 的角色，主人必须是他；找不到就跳过。不再查询 `chat_history`，也不再退回全局默认角色。
5. 已决定：维持。`POST /auth/password` 的字段是 `old_password` 和 `new_password`。
6. 已决定并实现。全库没有生产代码入队群记忆任务，群聊已下线。`enqueue_group_extraction` 和群提取函数已删除。删除护栏只接受私人任务；对应测试改成私人提取。
7. 已决定：维持。向量缓存键仍是行 id。检索先按用户和角色筛候选，再排序。
8. 已决定：维持。`tasks`、`accounts`、`accounting_records`、`period_records`、`user_stats`、`push_token` 只按 `user_id` 隔离，不加 `character_id`。
9. 已决定并实现。拼 prompt 时找不到角色就抛 `CharacterMissing`。聊天接口返回 404。写日记、事件日记、留言反应和记忆提取跳过并记日志，不用默认人设，也不用角色 id 充当名字。
10. 已决定：本阶段不做去重。以后若做，键里必须带上 `user_id` 和 `character_id`。
11. 已决定并实现。违禁词只取当前用户自己的角色名，缓存按用户分开。
'''


def _walk():
    import gojo_server
    app = gojo_server.app
    found = []
    for route in app.routes:
        methods = getattr(route, 'methods', None)
        path = getattr(route, 'path', None)
        if methods and path:
            for method in sorted(methods):
                if method == 'HEAD':
                    continue
                found.append((method, path, 'framework'))
        original = getattr(route, 'original_router', None)
        if original is None:
            continue
        for sub in original.routes:
            methods = getattr(sub, 'methods', None) or []
            path = getattr(sub, 'path', None)
            if not path:
                continue
            for method in sorted(methods):
                if method == 'HEAD':
                    continue
                found.append((method, path, 'api'))
    middleware = [m.cls.__name__ for m in app.user_middleware]
    mounts = [getattr(r, 'path', None) for r in app.routes if type(r).__name__ == 'Mount']
    return found, middleware, mounts


def main():
    found, middleware, mounts = _walk()
    doc_routes = {
        ('GET', '/docs'), ('GET', '/docs/oauth2-redirect'),
        ('GET', '/redoc'), ('GET', '/openapi.json'),
    }
    live = {(m, p) for m, p, _ in found}
    if os.environ.get('ENABLE_DOCS') != '1':
        for method, path in doc_routes:
            if (method, path) not in live:
                found.append((method, path, 'framework'))
        live = {(m, p) for m, p, _ in found}
    planned = {(m, p) for m, p, *_ in ROWS}
    missing = sorted(live - planned)
    extra = sorted(planned - live)
    if missing or extra:
        print('路由和矩阵不一致')
        for item in missing:
            print('  线上有、矩阵没有', item)
        for item in extra:
            print('  矩阵有、线上没有', item)
        return 1

    lines = [
        '# 权限矩阵',
        '',
        '由 `python scripts/list_routes.py` 生成。改计划时改脚本里的 `ROWS`，再跑一遍。',
        '',
        '- 起始 commit：`1cff3dd`（`perf/stream-tts-20261211`）',
        '- 基线 `pytest -q`：47 passed，1 failed。失败的是 `test_cache_epoch_invalidates_another_process`（Windows 没有 fork，CI 在 Ubuntu 上跑）。',
        f'- 中间件：{", ".join(middleware) or "无"}。`allow_origins` 来自 `CORS_ORIGINS`，默认两个正式域名。',
        '- 限流在鉴权之后、密码哈希和模型调用之前。聊天四个接口共用每人每分钟 12 次；流式同时 2 个。多进程时各算各的。',
        '- 文档页默认关闭：`ENABLE_DOCS=1` 才挂 `/docs`、`/redoc`、`/openapi.json`。',
        f'- 静态挂载：{mounts or "无"}。',
        '- 流式接口：`POST /chat/stream`（SSE，`text/event-stream`）。',
        '',
        '## 已注册接口',
        '',
        '| 方法 | 路径 | 现在的身份来源 | 计划权限 | 对象和归属检查 |',
        '|---|---|---|---|---|',
    ]
    order = {(m, p): i for i, (m, p, *_) in enumerate(ROWS)}
    for method, path, _kind in sorted(found, key=lambda item: (order[(item[0], item[1])], item[1], item[0])):
        row = next(r for r in ROWS if r[0] == method and r[1] == path)
        lines.append(f'| {row[0]} | `{row[1]}` | {row[2]} | {row[3]} | {row[4]} |')
    lines += [
        '',
        '## 本阶段将新增、目前还没注册',
        '',
        '| 方法 | 路径 | 身份来源 | 计划权限 | 对象和归属检查 |',
        '|---|---|---|---|---|',
    ]
    for row in PLANNED_NEW:
        lines.append(f'| {row[0]} | `{row[1]}` | {row[2]} | {row[3]} | {row[4]} |')
    lines.append(AUDIT.rstrip())
    lines.append('')
    out = os.path.join(ROOT, 'docs', 'SECURITY_MATRIX.md')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(lines))
    print(f'wrote {out} ({len(found)} routes)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
