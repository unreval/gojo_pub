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
    ('GET', '/character-deletion/capabilities', '无', '管理员或删除凭证', '只返回协议版本和服务器 id，不含私人内容'),
    ('POST', '/characters/{character_id}/permanent-deletion', '请求头 X-Character-Delete-Key', '管理员或删除凭证', '现有全服清除。凭证只留在服务器环境变量'),
    ('GET', '/character-deletions/{operation_id}', '请求头 X-Character-Delete-Key', '管理员或删除凭证', '只返回这次操作的回执'),
    ('GET', '/characters/{character_id}/deletion-state', 'path 的角色 id', '登录', '角色还在则必须属于当前用户；已删除的墓碑不向其他用户泄露'),
    ('PUT', '/characters/{character_id}/avatar', 'path 的角色 id', '登录', 'get_owned_character'),
    ('DELETE', '/characters/{character_id}/avatar', 'path 的角色 id', '登录', 'get_owned_character'),
    ('PUT', '/group/{gid}/avatar', 'path 的 gid', '删除', 'S5 删除。前端没有调用'),
    ('POST', '/chat/text', 'body user_id，缺省 default', '登录', '请求线程取 user.id；get_owned_character'),
    ('POST', '/chat/stream', 'body user_id，缺省 default', '登录', 'SSE。请求线程取出 user.id 再交给工作线程，工作线程不读请求'),
    ('POST', '/chat/proactive', 'body user_id，缺省 default', '登录', 'get_owned_character'),
    ('POST', '/chat/image', 'body user_id，缺省 default', '登录', 'get_owned_character；image_base64 超过 6000000 字符返回 413'),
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
    ('POST', '/diary/catch_up', '无，内部写死 TARGET_USER', '管理员', '只作用于管理员自己的角色，或只返回计数'),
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
    ('GET', '/proactive/pending', 'query user_id', '登录', '只拉当前用户的未读消息'),
    ('POST', '/proactive/read', 'body msg_ids', '登录', '只标记属于当前用户的消息'),
    ('POST', '/proactive/report_now', 'body user_id + character_id', '管理员', '只给管理员自己的角色生成'),
    ('GET', '/characters_all', '无', '登录', '只返回自己的角色'),
    ('GET', '/config/status', '无', '管理员', '只返回配没配和数据库通不通，不返回密钥和其他用户的数据'),
    ('GET', '/settings', '无', '管理员', '密钥打码，并返回 <KEY>_CONFIGURED'),
    ('PUT', '/settings', '无', '管理员', '打码值不覆盖；*_BASE_URL 必须是 https 且主机在白名单'),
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

PLANNED_NEW = [
    ('POST', '/push/unregister', 'Authorization 令牌', '登录', '只删除当前用户的这一条 push 令牌'),
]

AUDIT = '''
## 后台入口

这些入口不走 HTTP 令牌。S4 要求执行前确认角色的 `owner_id` 等于任务里的 `user_id`，否则跳过并记日志。

| 入口 | user_id 从哪来 | character_id 从哪来 |
|---|---|---|
| `backend/worker.py` | 自己没有。调用 `init_all()` 和 `start_background_jobs()` | 同上 |
| `diary_scheduler._loop` | 写死的 `TARGET_USER = user_mofpiyd7442ia7` | `list_characters()` 的全部角色 |
| `diary_scheduler.catch_up` | 参数，缺省仍是 `TARGET_USER` | 参数，缺省 `DIARY_CHARACTER` |
| `diary_scheduler` 留言反应 | 写死的 `TARGET_USER` | 当前轮到的角色 |
| `proactive_scheduler` 承诺 | `proactive_promise` 行上的 `user_id` | 同一行的 `character_id` |
| `proactive_scheduler` 日程提醒 | `tasks` 行上的 `user_id` | `_pick_character_for(user_id)`：先查并不存在的 `chat_history`，失败就退回全局 `DEFAULT_CHARACTER_ID` |
| `memory_jobs` 私人提取 | 入队时请求里的 `user_id` | 入队时的 `character_id` |
| `memory_jobs` 群提取 | 入队时的 `user_id` | 空；成员在 `extra_json` |
| `route_chat._start_relationship_update` | 这一轮请求里的 `user_id`（将改为令牌） | 这一轮的 `character_id`。请求里起线程 |
| `route_chat._finish_turn` 事件日记 | 同上 | 同上。`threading.Thread` 调 `maybe_write_diary_on_event` |
| `chat_stream` 的工作线程 | 现在直接读请求体 `data` | 请求线程先取出 `character_id`，工作线程仍读整个 `data` |

进程内缓存（S0 所见）：

- `config._cache`：全服 settings，纯配置，可以共用。
- `memory_search._CACHE` / `_MATRIX`：按表缓存全部用户的向量，键只有行 id。S4 检索必须先按用户和角色筛候选。
- `user_memory._char_names_cache`：全服角色名，不含私人正文。角色改成按人归属后，这份缓存不能再当成“所有人都能用的名字列表”喂进别人的 prompt。
- `ai_client._clients`：按 key 和 base_url 复用的 HTTP 客户端，不含用户正文。
- Anthropic prompt 缓存按内容匹配。不同用户的 system 内容不同，不会串。S4 再确认一次。

## 待决定（说明没覆盖，或和说明冲突）

1. `create-admin` 的参数里没有密码，但 `users.password_hash` 是 NOT NULL。建议：生成随机密码，只在命令输出里打印一次，和邀请码一样。不额外增加 `--password`，以免和写明的命令行不一致。S1 已按这个建议实现。
2. “每个业务 router 都 `Depends(current_user)`”和“永久删除仍接受 `X-Character-Delete-Key`”冲突。建议：`permanent-deletion` 和删除回执不套登录依赖，改为管理员令牌或删除凭证二选一。只拿凭证、没有登录态的现有调用方式继续有效。S3 已按这个建议实现；管理员令牌二选一留到 S5。
3. `GET /characters/{id}/deletion-state` 说明没写。墓碑表没有 owner。建议：角色还在时必须是主人；只剩墓碑时不向普通用户返回，避免枚举已删除 id。S3 已按这个建议实现：角色还在且属于当前用户才返回 `deleted: false`，其余 404。
4. `proactive_scheduler._pick_character_for` 查的是不存在的 `chat_history`。建议：改为该用户最近一条 `short_memory` 的角色，并且 `owner_id` 必须是他；对不上就跳过。这不改变召回排序，只是不再把提醒安到一个全局默认角色上。
5. `POST /auth/password` 没写请求字段名。S1 用 `old_password` 和 `new_password`。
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
        f'- 中间件：{", ".join(middleware) or "无"}。现在 `allow_origins=["*"]`。',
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
