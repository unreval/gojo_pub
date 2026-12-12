"""聊天路由：/chat/text（一次性返回） /chat/stream（流式 SSE） /chat/proactive

★ 输出协议：模型返回单行 JSON {"emotion":..,"messages":[{"jp","zh"}..], 可选 reminder 等}。
  解析宽松（从第一个 { 抠到配平的 }），失败重试，最后"纯日语救援"，再不行用兜底句。

★ /chat/stream：每个气泡一生成完就推给前端，语音并行合成、好一段推一段。
  首字时间 ≈ 模型吐出第一条气泡的时间，不用再等整段 JSON + 全部语音。
  事件：message / audio / replace / done / error（格式见 _stream_turn 注释）。

★ 记账：LLM 返回 pending_transaction 时只透传给前端（不写库），
  由前端确认卡引导用户核对后再 POST /accounting/records 落库。
"""
import json
import queue
import random
import re
import threading
import traceback

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, StreamingResponse

import auth
import rate_limit
import tts
from log_text import clip
from ai_client import chat_main, stream_main
from character_lifecycle import character_work, source_scope
from characters import get_owned_character
from config import EMOTIONS, TTS_PROVIDER
from db import get_conn
from memory_jobs import enqueue_private_extraction
from prompt import CharacterMissing, build_system_blocks, log_cache_usage
from task_dedup import find_similar_task   # ★ 模糊去重：同时段+意思相近就算同一件事
from tasks import (
    find_duplicate_task,
    find_and_delete_tasks_by_keyword,
    delete_latest_task,
)
from tts import tts_to_b64
from user_memory import (
    save_short_memory, get_short_memory,
    update_chat_days, SHORT_MEMORY_MAX,
)
from utils import (
    ingest_model_output, sanitize_user_reply, contains_offline_marker,
    finalize_user_messages, sanitize_jp, _slice_balanced_object,
)

router = APIRouter()


# 模型调用都经过这两个名字，测试可以直接 monkeypatch 掉。
def _create_json(model, max_tokens, system_blocks, messages):
    """一次完整调用，返回 (raw_text, response)。实现在 ai_client.chat_main。"""
    return chat_main(model, max_tokens, system_blocks, messages)


def _stream_json(model, max_tokens, system_blocks, messages):
    """流式调用，逐段 yield 文本。实现在 ai_client.stream_main。"""
    return stream_main(model, max_tokens, system_blocks, messages)


def _attach_audio(msgs, emotion, voice_id, enabled=True):
    """给每条气泡并行合成语音（总耗时≈最慢的一段）。enabled=False 时留空，
    前端之后按需调 /tts/resynth。"""
    if not enabled or not msgs:
        for m in msgs:
            m['audio_b64'] = ''
        return
    audios = tts.synth_many([m['jp'] for m in msgs], emotion, voice_id, fn=tts_to_b64)
    for m, a in zip(msgs, audios):
        m['audio_b64'] = a


def _msg_has_json_debris(m: dict) -> bool:
    """检测消息 dict 里的 jp/zh 是否含 JSON 结构残骸(如 `","messages":"jp":"`)。
    True = 消息脏了,不该用。用于所有 LLM 消息数组验证。"""
    jp = str(m.get('jp', ''))
    zh = str(m.get('zh', ''))
    if contains_offline_marker(jp) or contains_offline_marker(zh):
        return True
    for kw in ('"jp"', '"zh"', '"messages"', '"emotion"', '"moodshift"', '"anchor"'):
        if kw in jp or kw in zh:
            return True
    return False


def _valid_msg(m: dict) -> bool:
    """统一验证:jp/zh 都非空 + 没 JSON 残骸。"""
    if not str(m.get('jp', '')).strip() or not str(m.get('zh', '')).strip():
        return False
    return not _msg_has_json_debris(m)


def _parse_reply(raw: str):
    """把模型回复解析成 JSON。内部状态块会先被剥离。"""
    _, parsed, _ = ingest_model_output(raw)
    return parsed


def _ingest(raw: str, user_id: str, character_id: str):
    """所有模型原文的统一入口：拆内部状态 → 保存 → 返回 (parsed, visible)。"""
    visible, parsed, state = ingest_model_output(raw)
    if state:
        try:
            from relationship_state import save_offline_character_state
            save_offline_character_state(user_id, character_id, state)
            print(f'[{user_id}][{character_id}] 已保存 OFFLINE_CHARACTER_STATES '
                  f'keys={list(state.keys())}')
        except Exception as e:
            print(f'[{user_id}][{character_id}] 保存 OFFLINE_CHARACTER_STATES 失败: {e}')
    return parsed, visible


def _finalize_msgs(msgs):
    """发给前端的最后一道清洗。attempt / rescue / fallback 都走这里。"""
    return finalize_user_messages(msgs)


def _salvage_japanese(raw: str):
    """从模型没包成 JSON 的原始回复里，抢救出可用的日语当回复。
    用于：模型直接吐日语大白话、没输出 JSON 时，别浪费他真说的话。
    返回 {'jp':..., 'zh':...} 或 None。"""
    import re
    if not raw:
        return None
    text = sanitize_user_reply(raw).strip().strip('`').strip()
    if contains_offline_marker(text):
        print('[salvage] 仍含 OFFLINE_CHARACTER_STATES,放弃救援')
        return None

    # ★ 强化:如果原文里出现【多个】JSON 字段名残骸,说明这是【JSON 结构坏了】,
    #   不能当"纯日语"救,否则会把 `调皮","messages":"jp":"...` 直接塞给用户看
    #   (那种脏数据比默认兜底更糟)
    json_field_hits = 0
    for kw in ('"jp"', '"zh"', '"messages"', '"emotion"', '"moodshift"', '"anchor"'):
        if kw in text:
            json_field_hits += 1
    if json_field_hits >= 2:
        # 2 个及以上字段名残骸 = 明显是坏 JSON 泄露,不救
        print(f'[salvage] 检测到 JSON 结构泄露({json_field_hits} 个字段名),放弃救援')
        return None

    text = re.sub(r'^\s*\{?\s*"?(emotion|messages|jp|zh)"?\s*:?', '', text)
    text = text.replace('{', '').replace('}', '').replace('[', '').replace(']', '').strip()
    text = text.strip('"\'，, 。').strip()
    if not text:
        return None
    # 必须含有假名/日文汉字，才认为是"他真说了话"，否则宁可走兜底
    if not re.search(r'[\u3040-\u30ff\u4e00-\u9fff]', text):
        return None
    # ★ 再一次防御:救援后的文本里如果还包含 `"jp":`、`"zh":`、`"emotion"` 这些残骸,也算失败
    for kw in ('"jp"', '"zh"', '"messages"', '"emotion"', '"moodshift"', '"anchor"'):
        if kw in text:
            print(f'[salvage] 救援后仍含 JSON 残骸 {kw},放弃')
            return None
    text = sanitize_user_reply(text)
    # 截断过长的（避免把一堆乱码全塞进去）
    jp = text[:200].strip()
    zh = _quick_translate(jp)
    return {'jp': jp, 'zh': zh}


def _quick_translate(jp: str) -> str:
    """把一句日语快速翻成中文（救援用）。失败就返回空串，不阻断主流程。"""
    if not jp:
        return ''
    prompt = f'把下面这句日语忠实翻译成中文，只输出译文本身，不要解释、不要引号：\n{jp}'
    try:
        # 走统一入口，claude / deepseek 都能用
        from llm import call_llm
        out = call_llm('你是一个翻译器，只输出译文。', 
                       [{'role': 'user', 'content': prompt}],
                       max_tokens=200, temperature=0.3, prefer_fast=True)
        return out.strip().strip('「」"\'。 ').strip()
    except Exception as e:
        print(f'[quick_translate] 失败：{e}')
        return ''


# ★ 记账透传辅助：只做基本形状校验,不写库(由前端确认后 POST /accounting/records)
def _extract_pending_tx(result: dict, user_id: str, tag: str = 'chat'):
    """从模型回复里抠出 pending_transaction 字段,校验后返回给前端。
    校验失败或字段不存在都返回 None,不抛错(记账不应影响主对话)。"""
    pt = result.get('pending_transaction') if isinstance(result, dict) else None
    if not pt:
        return None
    try:
        amt = float(pt.get('amount', 0))
        typ = pt.get('type')
        desc = (pt.get('desc') or '').strip()
        if amt > 0 and typ in ('in', 'out') and desc:
            out = {
                'type': typ,
                'category': pt.get('category', '其他'),
                'amount': amt,
                'desc': desc,
                'account_hint': pt.get('account_hint', ''),
                'date': pt.get('date'),
                'time': pt.get('time'),
            }
            print(f'[{user_id}] 💰 [{tag}] 检测到待确认记账 {typ} ¥{amt} {clip(desc)}')
            return out
    except Exception as e:
        print(f'[{user_id}] [{tag}] pending_transaction 解析失败:{e}')
    return None


# ═══════════════════════════════════════════════════════════════════
# ★ v4 感情判断异步触发器
# ═══════════════════════════════════════════════════════════════════
@character_work
def _fire_relationship_update(user_id, character_id, user_text, full_jp,
                              core_snippet, recent_ctx):
    import sys
    import traceback

    def _log(msg):
        sys.stderr.write(msg + '\n')
        sys.stderr.flush()

    from ownership import owner_matches
    if not owner_matches(character_id, user_id):
        return
    try:
        from relationship_engine import process_turn
        _log(f'[rel_update] start {user_id}/{character_id}')
        result = process_turn(
            user_id=user_id,
            character_id=character_id,
            user_message=user_text,
            character_reply=full_jp,
            character_core_snippet=core_snippet,
            recent_context=recent_ctx,
        )
        sig_n = result.get('signals_extracted', 0)
        app_n = result.get('signals_applied', 0)
        err = result.get('observer_error')
        actions = [a.get('result', {}).get('action', '?')
                   for a in result.get('applied', [])
                   if a.get('result')]
        _log(f'[rel_update] done {user_id}/{character_id} '
             f'signals={sig_n} applied={app_n} '
             f'actions={actions} err={err}')
    except Exception as e:
        _log(f'[rel_update] EXCEPTION {user_id}/{character_id}: {type(e).__name__}: {e}')
        _log(traceback.format_exc())


def _start_relationship_update(user_id, character_id, user_text, full_jp,
                               char, short_memories):
    core_snippet = (char.get('core_prompt') or '')[:300]
    recent_ctx = [{'role': r, 'content': c} for r, c in (short_memories or [])[-6:]]
    threading.Thread(
        target=_fire_relationship_update,
        args=(user_id, character_id, user_text, full_jp, core_snippet, recent_ctx),
        daemon=True,
    ).start()



# ═══════════════════════════════════════════════════════════════════
#  一轮对话 = 准备 → 生成 → 收尾。/chat/text 和 /chat/stream 共用。
# ═══════════════════════════════════════════════════════════════════

_FALLBACK_POOL = [
    {'jp': 'ん？ちょっと聞き取れなかった。もう一回言って。', 'zh': '嗯？没太听清，再说一遍。'},
    {'jp': 'さあ、なんだろうね。', 'zh': '谁知道呢。'},
    {'jp': 'へえ、それで？', 'zh': '哦？然后呢？'},
    {'jp': 'ふっ、急にどうしたの。', 'zh': '哼，怎么突然这样。'},
]


def _prepare_turn(data):
    """返回 (ctx, None)；或 (None, (payload, status)) 表示直接结束（参数错 / 角色忙）。"""
    user_text    = data.get('text', '')
    user_id      = data.get('user_id') or ''
    character_id = data.get('character_id') or ''

    if not user_text:
        return None, ({'error': 'no input'}, 400)

    char = get_owned_character(character_id, user_id)
    if not char:
        return None, ({'error': 'not found'}, 404)

    # ★ 角色日程:他现在可能真的走不开(上课/出任务/洗澡)。
    # ★ 角色日程:他现在可能真的走不开(上课/出任务/洗澡)。
    #   走不开就【只已读不回】,并排一条 promise 等忙完再回 ——
    #   这比秒回一句"我在忙"更像真人。
    #   ⚠️ 需要 char_schedule 表里有当天日程。schedule_engine 每天自动生成;
    #      也可以在 App 里由用户主动触发 ensure_today()。
    #      如果 DB 里根本没日程,这段整个跳过,回退到正常流程,不影响老用户。
    try:
        import db_schedule, db_promise
        from datetime import datetime as _dt, timedelta as _td
        from config import CN_TZ as _CN_TZ
        _now_dt = _dt.now(_CN_TZ)
        act = db_schedule.get_current_activity(character_id, user_id, _now_dt)
        if act and not act['can_reply']:
            # 先把这句话存进短期记忆,不然他忙完回来不知道你说了啥
            save_short_memory(user_id, 'user', user_text, character_id)

            free_at = db_schedule.get_next_free_time(character_id, user_id, _now_dt) or act['end_time']
            try:
                hh, mm = free_at.split(':')
                trigger_at = _now_dt.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
                if trigger_at <= _now_dt:          # 跨到明天了
                    trigger_at += _td(days=1)

                # ★ 关键去重:用户在你忙的期间连发几条,不要每条都建 promise ——
                #   否则你"忙完"那一刻 scheduler 会一次触发多条 promise,
                #   生成 4-5 条内容相似的复读消息。
                #   做法:查一下最近 6h 内有没有还没触发的 once promise,
                #   有 → 合并进那条的 context;没有 → 才新建。
                _conn = get_conn()
                _cur = _conn.cursor()
                try:
                    _cur.execute(
                        """SELECT id, context FROM proactive_promise
                           WHERE character_id=%s AND user_id=%s
                             AND trigger_kind='once'
                             AND is_fired=FALSE AND is_active=TRUE
                             AND created_at >= NOW() - INTERVAL '6 hours'
                           ORDER BY created_at DESC LIMIT 1""",
                        (character_id, user_id))
                    _row = _cur.fetchone()
                    if _row:
                        # 已经有一条待触发的 promise → 追加这句进去,并把触发时间刷成最新的 free_at
                        _pid, _existing_ctx = _row
                        _new_ctx = (_existing_ctx or '') + f'\n她后来又说:「{user_text[:150]}」'
                        _cur.execute(
                            """UPDATE proactive_promise
                               SET context=%s, trigger_at=%s
                               WHERE id=%s""",
                            (_new_ctx, trigger_at, _pid))
                        _conn.commit()
                        print(f'[{user_id}] 📵 追加到已有 promise #{_pid},合并回复不复读')
                    else:
                        db_promise.add_promise(
                            character_id=character_id, user_id=user_id,
                            trigger_kind='once', trigger_at=trigger_at,
                            context=(f'刚才我在{act["title"]}(走不开),没能回她。'
                                     f'她当时说:「{user_text[:150]}」。'
                                     f'现在忙完了,回一下她 —— 可以顺口提一句刚才在忙什么。'
                                     f'如果她期间还说了别的事,把话头拢起来一起回,别逐条应答。'),
                            origin_text=user_text[:200],
                        )
                        print(f'[{user_id}] 📵 {character_id} 正在「{act["title"]}」,只已读,{free_at} 忙完再回')
                finally:
                    _cur.close()
                    _conn.close()
            except Exception as _e:
                print(f'[{user_id}] 排延迟回复失败:{_e}')

            return None, ({
                'busy': True,
                'activity': act['title'],
                'location': act.get('location', ''),
                'until': act['end_time'],
                'free_at': free_at,
                'total_days': update_chat_days(user_id),
            }, 200)
    except Exception as _e:
        # ★ 日程系统不可用 / 无日程 → 静默跳过,走正常聊天流程
        print(f'[{user_id}] 日程检查跳过(不影响聊天):{_e}')

    total_days = update_chat_days(user_id)
    short_memories = get_short_memory(user_id, SHORT_MEMORY_MAX, character_id)

    messages = [{'role': r, 'content': c} for r, c in short_memories]
    messages.append({'role': 'user', 'content': user_text})

    recall_query = user_text
    if short_memories:
        recall_query = user_text + ' ' + ' '.join(c for _, c in short_memories[-2:])

    try:
        system_blocks = build_system_blocks(user_id, character_id, recall_query)
    except CharacterMissing:
        return None, ({'error': 'not found'}, 404)

    return {
        'user_text': user_text, 'user_id': user_id, 'character_id': character_id,
        'char': char, 'total_days': total_days, 'short_memories': short_memories,
        'messages': messages,
        'system_blocks': system_blocks,
        'last_visible': '',   # 剥离内部状态后的可见原文，用于"纯日语救援"
    }, None


def _accept(raw, ctx):
    """解析一次模型原文；合格返回 dict，否则 None。"""
    parsed, visible = _ingest(raw, ctx['user_id'], ctx['character_id'])
    if visible:
        ctx['last_visible'] = visible
    elif raw:
        ctx['last_visible'] = sanitize_user_reply(raw)
    if parsed and isinstance(parsed.get('messages'), list) and len(parsed['messages']) > 0:
        if all(_valid_msg(m) for m in parsed['messages']):
            return parsed
    return None


def _generate_reply(ctx, attempts=3):
    """同步生成：最多 attempts 次，再不行救援 / 兜底。总会返回一个 result。"""
    uid, cid = ctx['user_id'], ctx['character_id']
    for attempt in range(attempts):
        try:
            raw, response = _create_json('main', 4096, ctx['system_blocks'], ctx['messages'])
            log_cache_usage(f'chat:{cid}', response)
            print(f'[{uid}][{cid}] attempt {attempt+1}: {clip(raw)}')
            result = _accept(raw, ctx)
            if result:
                return result
        except Exception as e:
            print(f'attempt {attempt+1} error: {type(e).__name__}: {e}')
            traceback.print_exc()
    return _rescue(ctx)


def _rescue(ctx):
    # ★ 纯日语救援：模型说了日语但没包成 JSON 时，用上他真正说的话，比兜底自然。
    #   只用剥离内部状态后的 visible，避免 OFFLINE_CHARACTER_STATES 漏到手机上。
    if ctx['last_visible']:
        salvaged = _salvage_japanese(ctx['last_visible'])
        if salvaged:
            print(f"[{ctx['user_id']}][{ctx['character_id']}] 纯日语救援：{clip(salvaged['jp'])}")
            return {'emotion': '平静', 'messages': [salvaged]}
    return {'emotion': '调皮', 'messages': [random.choice(_FALLBACK_POOL)]}


def _norm_emotion(e):
    return e if e in EMOTIONS else '平静'


def _finish_turn(ctx, result, msgs=None, tts_enabled=True):
    """存记忆、触发后台任务、处理提醒/记账/承诺，返回给前端的 dict。
    msgs 已给出时（流式路径）不再合成语音，由调用方负责。"""
    user_text, user_id, character_id = ctx['user_text'], ctx['user_id'], ctx['character_id']
    char, total_days = ctx['char'], ctx['total_days']
    emotion = _norm_emotion(result.get('emotion', '平静'))
    synth = msgs is None
    if synth:
        msgs = _finalize_msgs(result.get('messages', []))

    full_jp = ' '.join(m['jp'] for m in msgs)
    save_short_memory(user_id, 'user', user_text, character_id)
    save_short_memory(user_id, 'assistant', full_jp, character_id)
    enqueue_private_extraction(user_id, user_text, full_jp, character_id)
    # ★ 事件驱动日记：聊到大事时，他会因为"这事值得记"而写一篇（后台，不阻塞回复）
    try:
        import diary_engine
        threading.Thread(target=diary_engine.maybe_write_diary_on_event,
                         args=(character_id, user_id, user_text, full_jp),
                         daemon=True).start()
    except Exception:
        pass

    # ★ v4 感情账本异步更新
    _start_relationship_update(user_id, character_id, user_text, full_jp,
                               char, ctx['short_memories'])

    if synth:
        _attach_audio(msgs, emotion, char.get('voice_id'), tts_enabled)
        print(f'[TTS:{TTS_PROVIDER}] {character_id} emotion={emotion} segs={len(msgs)} days={total_days}')

    cancelled_tasks = []
    if result.get('cancel_reminder'):
        cancel = result['cancel_reminder']
        keyword = (cancel.get('keyword') or '').strip()
        latest = cancel.get('latest', False)
        try:
            if keyword:
                deleted = find_and_delete_tasks_by_keyword(user_id, keyword, latest_only=True)
            elif latest:
                deleted = delete_latest_task(user_id)
            else:
                deleted = []
            for task_id, notif_id in deleted:
                cancelled_tasks.append({'task_id': task_id, 'notification_id': notif_id})
                print(f'[{user_id}] 🗑️ 已取消任务 id={task_id} keyword={clip(keyword or "(latest)")}')
        except Exception as e:
            print(f'取消提醒失败：{e}')

    reminder_data = None
    if result.get('reminder'):
        rem = result['reminder']
        reminder_data = {
            'date': rem.get('date'),
            'time': rem.get('time'),
            'content': rem.get('content', ''),
            'notification': rem.get('notification', ''),
        }
        try:
            existing = find_duplicate_task(
                user_id,
                reminder_data['content'],
                reminder_data['date'],
                reminder_data['time'],
            )
            similar = None
            if not existing:
                similar = find_similar_task(
                    user_id,
                    reminder_data['content'],
                    reminder_data['date'],
                    reminder_data['time'],
                )
            if existing or similar:
                if existing:
                    task_id, _ = existing
                    same_title = reminder_data['content']
                else:
                    task_id, _notif, same_title = similar
                    print(f'[{user_id}] 🔁 同时段已有相近提醒「{clip(same_title)}」，跳过新建：{clip(reminder_data["content"])}')
                reminder_data['task_id'] = task_id
                reminder_data['duplicate'] = True
                print(f'[{user_id}] 🔁 提醒已存在 task_id={task_id}，跳过新建')
            else:
                conn = get_conn()
                try:
                    cur = conn.cursor()
                    cur.execute(
                    '''INSERT INTO tasks (user_id, title, category, due_date, due_time, reminder_minutes)
                       VALUES (%s, %s, %s, %s, %s, %s) RETURNING id''',
                    (user_id, reminder_data['content'], '个人',
                     reminder_data['date'], reminder_data['time'], 0)
                )
                    task_id = cur.fetchone()[0]
                    conn.commit()
                    cur.close()
                    conn.close()
                    reminder_data['task_id'] = task_id
                    reminder_data['duplicate'] = False
                    print(f'[{user_id}] ✅ 提醒已保存 task_id={task_id}')
                finally:
                    conn.close()
        except Exception as e:
            print(f'提醒保存失败：{e}')

    # ★ 记账透传（只透传给前端,不写库；前端确认卡引导用户核对账户后 POST /accounting/records）
    pending_tx = _extract_pending_tx(result, user_id, tag='chat')

    # ★ 承诺处理:LLM 决定"以后要主动开口"时,存到 proactive_promise 表,scheduler 到时候触发
    saved_promise = None
    if result.get('proactive_promise'):
        try:
            import db_promise
            from datetime import datetime as _dt
            pp = result['proactive_promise']
            kind = pp.get('trigger_kind')
            context_ = (pp.get('context') or '').strip()
            if kind == 'once' and pp.get('trigger_at') and context_:
                # 解析 YYYY-MM-DD HH:MM
                trigger_at = _dt.strptime(pp['trigger_at'], '%Y-%m-%d %H:%M')
                pid = db_promise.add_promise(
                    character_id=character_id, user_id=user_id,
                    trigger_kind='once', trigger_at=trigger_at,
                    context=context_, origin_text=user_text[:200]
                )
                saved_promise = {'id': pid, 'kind': 'once', 'trigger_at': pp['trigger_at'], 'context': context_}
                print(f'[{user_id}] 🤝 记下承诺 #{pid} once @ {pp["trigger_at"]}: {clip(context_)}')
            elif kind == 'daily' and pp.get('trigger_time') and context_:
                pid = db_promise.add_promise(
                    character_id=character_id, user_id=user_id,
                    trigger_kind='daily', trigger_time=pp['trigger_time'],
                    context=context_, origin_text=user_text[:200]
                )
                saved_promise = {'id': pid, 'kind': 'daily', 'trigger_time': pp['trigger_time'], 'context': context_}
                print(f'[{user_id}] 🤝 记下承诺 #{pid} daily @ {pp["trigger_time"]}: {clip(context_)}')
            else:
                print(f'[{user_id}] proactive_promise 字段不全,跳过 kind={kind}')
        except Exception as e:
            print(f'[{user_id}] proactive_promise 保存失败:{e}')

    resp = {'emotion': emotion, 'messages': msgs, 'total_days': total_days}
    if reminder_data:
        resp['reminder'] = reminder_data
    if cancelled_tasks:
        resp['cancelled_tasks'] = cancelled_tasks
    if pending_tx:
        resp['pending_transaction'] = pending_tx
    if saved_promise:
        resp['saved_promise'] = saved_promise
    _save_chat_bubbles(user_id, character_id, user_text, msgs)
    return resp


def _save_chat_bubbles(user_id, character_id, user_text, msgs):
    """一轮成功结束才写。用户一条，角色每个气泡一条。忙早退和报错不走到这里。"""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            '''INSERT INTO chat_messages (user_id, character_id, role, zh)
               VALUES (%s, %s, 'user', %s)''',
            (user_id, character_id, user_text),
        )
        for m in msgs:
            cur.execute(
                '''INSERT INTO chat_messages (user_id, character_id, role, jp, zh)
                   VALUES (%s, %s, 'assistant', %s, %s)''',
                (user_id, character_id, m.get('jp') or '', m.get('zh') or ''),
            )
        conn.commit()
        cur.close()
        conn.close()
    finally:
        conn.close()


def _message_limit(limit: int) -> int:
    if limit < 1:
        return 50
    return min(limit, 100)


@router.get('/chat/messages')
def list_chat_messages(character_id: str = '', after_id: int = 0, limit: int = 50,
                       user: auth.User = Depends(auth.current_user)):
    """只返回当前用户、并且是他自己角色的气泡。id 升序，便于 after_id 续拉。"""
    if not get_owned_character(character_id, user.id):
        return JSONResponse({'error': 'not found'}, status_code=404)
    after = after_id if after_id > 0 else 0
    page = _message_limit(limit)
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            '''SELECT id, role, jp, zh, created_at, image_id
               FROM chat_messages
               WHERE user_id = %s AND character_id = %s AND id > %s
               ORDER BY id ASC
               LIMIT %s''',
            (user.id, character_id, after, page),
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
    finally:
        conn.close()
    messages = []
    for row in rows:
        item = {
            'id': row[0],
            'role': row[1],
            'jp': row[2],
            'zh': row[3],
            'created_at': row[4].isoformat() if row[4] is not None else None,
        }
        if row[5] is not None:
            item['image_url'] = f'/chat/images/{row[5]}'
        messages.append(item)
    return {'messages': messages}


@router.post('/chat/text')
@character_work
def chat_text(data: dict, user: auth.User = Depends(auth.current_user)):
    """一次性返回整轮回复。body 可带 "tts": false —— 不等语音，前端之后调 /tts/resynth。"""
    data = dict(data)
    data['user_id'] = user.id
    ctx, early = _prepare_turn(data)
    if early:
        return JSONResponse(early[0], status_code=early[1])
    limited = rate_limit.reject(rate_limit.CHAT, user.id)
    if limited:
        return limited
    result = _generate_reply(ctx)
    return JSONResponse(_finish_turn(ctx, result, tts_enabled=data.get('tts', True) is not False))


# ─────────────────── 流式 ───────────────────

_EMOTION_RE = re.compile(r'"emotion"\s*:\s*"([^"]*)"')
_MESSAGES_RE = re.compile(r'"messages"\s*:\s*\[')


class _StreamParser:
    """边收边解析 messages 数组：每凑齐一个 {"jp","zh"} 对象就吐出来。

    清洗规则和 finalize_user_messages 完全一致（含"极短句并到下一句"），
    所以正常情况下流式吐出的气泡 == 最后整段解析的结果。对不上时调用方发 replace。
    遇到任何意外（脏数据 / 结构不对）就停止吐，交给最后的整段校验处理。
    """

    def __init__(self):
        self.buf = ''
        self.pos = None
        self.stopped = False
        self.emotion = None
        self.pending = None
        self.emitted = []

    def feed(self, delta):
        self.buf += delta
        if self.emotion is None:
            m = _EMOTION_RE.search(self.buf)
            if m:
                self.emotion = _norm_emotion(m.group(1))
        if self.pos is None:
            m = _MESSAGES_RE.search(self.buf)
            if not m:
                return []
            self.pos = m.end()
        out = []
        while not self.stopped:
            i = self.pos
            while i < len(self.buf) and self.buf[i] in ' \t\r\n,':
                i += 1
            self.pos = i
            if i >= len(self.buf):
                break
            if self.buf[i] != '{':          # ']' = 数组结束；其他字符 = 结构异常
                self.stopped = True
                break
            obj = _slice_balanced_object(self.buf, i)
            if obj is None:                 # 还没收完这个对象
                break
            self.pos = i + len(obj)
            try:
                m = json.loads(obj)
            except ValueError:
                self.stopped = True
                break
            if not isinstance(m, dict) or not _valid_msg(m):
                self.stopped = True
                break
            out.extend(self._push(m))
        return out

    def close(self):
        out = []
        if self.pending is not None:
            out.append(self._emit(self.pending))
            self.pending = None
        return out

    def _push(self, m):
        jp = sanitize_jp(sanitize_user_reply(str(m.get('jp', '') or '')))
        zh = sanitize_user_reply(str(m.get('zh', '') or ''))
        if not jp.strip() and not zh.strip():
            return []
        cur = dict(m, jp=jp, zh=zh)
        if self.pending is not None:      # 和 merge_only_extreme_short 同样的合并
            p, self.pending = self.pending, None
            return [self._emit({'jp': p['jp'].rstrip('。') + '。' + cur['jp'],
                                'zh': p['zh'] + cur['zh'], 'audio_b64': ''})]
        if len(jp) < 6:
            self.pending = cur
            return []
        return [self._emit(cur)]

    def _emit(self, m):
        self.emitted.append(m)
        return len(self.emitted) - 1, m


def _same_msgs(a, b):
    return [(m['jp'], m['zh']) for m in a] == [(m['jp'], m['zh']) for m in b]


def _stream_turn(data, emit):
    """事件（每条都是 SSE: event + JSON data）：
      message  {index, jp, zh, emotion}      一条气泡生成好了，先显示
      audio    {index, audio_b64}            这条气泡的语音（可能乱序到达；失败为 ''）
      replace  {emotion, messages:[{jp,zh}]} 最终结果和已推送的不一致（重试/救援过），整体替换，
                                             之后的 audio 按新 index 来
      done     {...和 /chat/text 一样的字段, messages 里不含 audio_b64}
               角色忙时 done 里是 {busy: true, ...}
      error    {error}
    """
    ctx, early = _prepare_turn(data)
    if early:
        emit('done' if early[1] == 200 else 'error', early[0])
        return

    want_tts = data.get('tts', True) is not False
    voice_id = ctx['char'].get('voice_id')
    uid, cid = ctx['user_id'], ctx['character_id']
    parser = _StreamParser()
    audio = {}                     # index -> Future
    sent = set()

    def start_audio(i, m, emotion):
        if want_tts:
            audio[i] = tts.submit(m['jp'], emotion, voice_id, fn=tts_to_b64)

    def flush_audio(wait=False):
        for i, fut in list(audio.items()):
            if i not in sent and (wait or fut.done()):
                sent.add(i)
                emit('audio', {'index': i, 'audio_b64': fut.result() or ''})

    def push(items):
        for i, m in items:
            emo = parser.emotion or '平静'
            emit('message', {'index': i, 'jp': m['jp'], 'zh': m['zh'], 'emotion': emo})
            start_audio(i, m, emo)

    parts = []
    try:
        for delta in _stream_json('main', 4096, ctx['system_blocks'], ctx['messages']):
            parts.append(delta)
            push(parser.feed(delta))
            flush_audio()
        push(parser.close())
    except Exception as e:
        print(f'[{uid}][{cid}] stream error: {type(e).__name__}: {e}')
    raw = ''.join(parts).strip()
    print(f'[{uid}][{cid}] stream: {clip(raw)}')

    result = _accept(raw, ctx) if raw else None
    if result is None:
        result = _generate_reply(ctx, attempts=2)     # 流式那次算第 1 次
    emotion = _norm_emotion(result.get('emotion', '平静'))
    msgs = _finalize_msgs(result.get('messages', []))

    if not _same_msgs(msgs, parser.emitted):
        audio.clear()                                  # 旧语音作废，不再推
        sent.clear()
        emit('replace', {'emotion': emotion,
                         'messages': [{'jp': m['jp'], 'zh': m['zh']} for m in msgs]})
        for i, m in enumerate(msgs):
            start_audio(i, m, emotion)

    resp = _finish_turn(ctx, result, msgs=msgs)
    flush_audio(wait=True)
    resp['messages'] = [{k: v for k, v in m.items() if k != 'audio_b64'} for m in msgs]
    emit('done', resp)


@router.post('/chat/stream')
def chat_stream(data: dict, user: auth.User = Depends(auth.current_user)):
    """流式版 /chat/text（SSE）。请求体和 /chat/text 相同。

    真正的工作在独立线程里跑完：用户中途退出页面，这一轮照样生成、存记忆，不会半截丢掉。
    用户 id 在请求线程取出。工作线程只读这份普通字典，不碰请求对象。
    """
    payload = dict(data)
    payload['user_id'] = user.id
    character_id = payload.get('character_id') or ''
    if not get_owned_character(character_id, user.id):
        return JSONResponse({'error': 'not found'}, status_code=404)
    busy = rate_limit.acquire_stream(user.id)
    if busy:
        return busy
    limited = rate_limit.reject(rate_limit.CHAT, user.id)
    if limited:
        rate_limit.release_stream(user.id)
        return limited
    q = queue.Queue()

    def emit(event, payload_event):
        q.put((event, payload_event))

    def work():
        try:
            with source_scope([character_id]):
                try:
                    _stream_turn(payload, emit)
                except Exception as e:
                    traceback.print_exc()
                    emit('error', {'error': f'{type(e).__name__}: {e}'})
                finally:
                    q.put(None)
        finally:
            rate_limit.release_stream(user.id)

    threading.Thread(target=work, daemon=True, name='chat-stream').start()

    def events():
        while True:
            item = q.get()
            if item is None:
                return
            event, payload = item
            yield f'event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n'

    return StreamingResponse(events(), media_type='text/event-stream',
                             headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


# ─────────────────── 主动消息（日程提醒 / 超时追问） ───────────────────

@router.post('/chat/proactive')
@character_work
def chat_proactive(data: dict, user: auth.User = Depends(auth.current_user)):
    user_id      = user.id
    task_title   = data.get('task_title', '')
    mode         = data.get('mode', 'remind')
    character_id = data.get('character_id') or ''

    if not task_title:
        return JSONResponse({'error': 'no task'}, status_code=400)

    char = get_owned_character(character_id, user_id)
    if not char:
        return JSONResponse({'error': 'not found'}, status_code=404)
    limited = rate_limit.reject(rate_limit.CHAT, user.id)
    if limited:
        return limited

    if mode == 'remind':
        trigger = f'【系统触发：到提醒时间了】现在该主动提醒对方去做这件事："{task_title}"。语气慵懒又带点关心，1条气泡。'
    else:
        trigger = f'【系统触发：超时未完成】对方之前要做"{task_title}"，已经过了时间没动静。主动问她做完了没，带点调侃或假装不在意的关心，1条气泡。'

    short_memories = get_short_memory(user_id, 4, character_id)
    messages = [{'role': r, 'content': c} for r, c in short_memories]
    messages.append({'role': 'user', 'content': trigger})

    try:
        system_blocks = build_system_blocks(user_id, character_id, task_title)
    except CharacterMissing:
        return JSONResponse({'error': 'not found'}, status_code=404)

    result = None
    for attempt in range(3):
        try:
            raw, response = _create_json('main', 400, system_blocks, messages)
            log_cache_usage(f'proactive:{character_id}', response)
            parsed, _ = _ingest(raw, user_id, character_id)
            if parsed and isinstance(parsed.get('messages'), list) and len(parsed['messages']) > 0:
                if all(_valid_msg(m) for m in parsed['messages']):
                    result = parsed
                    break
        except Exception as e:
            print(f'[proactive] attempt {attempt+1} error: {e}')

    if not result:
        if mode == 'remind':
            result = {'emotion': '调皮', 'messages': [{'jp': f'おい、{task_title}の時間だよ。', 'zh': f'喂，该{task_title}了哦。'}]}
        else:
            result = {'emotion': '疑惑', 'messages': [{'jp': f'{task_title}、ちゃんとやった？', 'zh': f'{task_title}，好好做了吗？'}]}

    emotion = result.get('emotion', '平静')
    if emotion not in EMOTIONS:
        emotion = '平静'

    msgs = _finalize_msgs(result.get('messages', []))

    full_jp = ' '.join(m['jp'] for m in msgs)
    save_short_memory(user_id, 'assistant', full_jp, character_id)

    _attach_audio(msgs, emotion, char.get('voice_id'))

    import proactive_msg
    kind = 'remind' if mode == 'remind' else 'overdue'
    for item in msgs:
        proactive_msg.add_proactive_msg(
            character_id, user_id, kind,
            item.get('jp') or '', item.get('zh') or '', emotion, item.get('audio_b64') or '',
        )

    print(f'[proactive] {character_id} mode={mode} task={clip(task_title)}')
    return JSONResponse({'emotion': emotion, 'messages': msgs})
