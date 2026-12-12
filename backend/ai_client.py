"""统一 LLM 客户端 adapter —— 让代码不用管走 Anthropic 还是 DeepSeek

★ v3：Provider 优先，避免中转 API 用户被劫持到官方 Anthropic
  用户在 App 里选了 provider=deepseek → 所有请求走 OpenAI 兼容路径
  (可以是 deepseek 官方,也可以是任何中转 tdyun/anyrouter/oneapi 等)
  用户选 claude → 所有走官方 Anthropic 直连
  没选 → 按 model 前缀分派(向下兼容)

★ v2：所有配置改为运行时读 config.get_setting()，
  这样在 App 设置页里改 key / base_url / 模型，下一次调用立刻生效，
  不用重启服务、不用动 Zeabur 环境变量。

用法:
    from ai_client import create_chat
    import config
    text, usage = create_chat(
        model=config.get_setting('MODEL_CN_AUX'),
        messages=[{'role': 'user', 'content': '...'}],
        max_tokens=400,
    )

按 provider(优先) 或 model 前缀(兜底) 分发:
- provider=deepseek → OpenAI 兼容接口(可指向中转) —— 不管模型前缀
- provider=claude   → Anthropic 原生 SDK —— 不管模型前缀
- 未设 provider,按前缀:
  - 'claude-*' / 'anthropic-*' → Anthropic
  - 其他 → OpenAI 兼容
"""
import json
import threading

import anthropic
import requests
from requests.adapters import HTTPAdapter

import config
from log_text import clip
from net_guard import check_base_url, guarded_post

DEFAULT_DEEPSEEK_BASE = 'https://api.deepseek.com'
TIMEOUT = 60

# ── 共享连接 ──
# 以前每次调用都新建 client / 新开 TCP+TLS，单这一步每次要多花 100~300ms。
# 现在按 (key, base_url) 缓存 Anthropic client，HTTP 请求统一走一个连接池。
_http = requests.Session()
_http.mount('https://', HTTPAdapter(pool_connections=16, pool_maxsize=64))
_http.mount('http://', HTTPAdapter(pool_connections=16, pool_maxsize=64))
_clients = {}
_clients_lock = threading.Lock()


def http():
    """所有出站 HTTP（中转 / DeepSeek / Fish / embedding）共用的连接池。"""
    return _http


def anthropic_client(api_key, base_url=None):
    target = (base_url or 'https://api.anthropic.com').strip()
    check_base_url(target)
    key = (api_key, target)
    client = _clients.get(key)
    if client is None:
        with _clients_lock:
            client = _clients.get(key)
            if client is None:
                import httpx2
                kwargs = {
                    'api_key': api_key,
                    'timeout': TIMEOUT,
                    'http_client': httpx2.Client(follow_redirects=False, timeout=TIMEOUT),
                }
                if base_url:
                    kwargs['base_url'] = target
                client = anthropic.Anthropic(**kwargs)
                _clients[key] = client
    return client


def extract_text(resp) -> str:
    """从 Anthropic / 中转响应里只拼接 text block。

    Claude 开启 thinking 后，content 可能是 [ThinkingBlock, TextBlock, ...]。
    ThinkingBlock 没有 .text，直接 content[0].text 会 AttributeError。
    """
    if resp is None:
        return ''
    if isinstance(resp, str):
        return resp
    content = getattr(resp, 'content', None)
    if content is None and isinstance(resp, (list, tuple)):
        content = resp
    return extract_content_blocks(content)


def extract_content_blocks(content) -> str:
    if not content:
        return ''
    if isinstance(content, str):
        return content
    parts = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
            continue
        if isinstance(block, dict):
            if (block.get('type') or 'text') == 'text':
                parts.append(block.get('text') or '')
            continue
        btype = getattr(block, 'type', None)
        if hasattr(btype, 'value'):
            btype = btype.value
        if btype in (
            'thinking', 'redacted_thinking',
            'tool_use', 'server_tool_use', 'web_search_tool_result',
        ):
            continue
        text = getattr(block, 'text', None)
        if text:
            parts.append(text)
    return ''.join(parts)


def _warn_if_truncated(model, resp, text):
    stop = getattr(resp, 'stop_reason', None)
    if stop == 'max_tokens':
        print(
            f'[ai_client] ⚠️ {model} 输出被 max_tokens 截断'
            f'(正文 {len(text or "")} 字) -> 请调大 max_tokens'
        )


def _thinking_not_supported(err) -> bool:
    msg = str(err).lower()
    return 'thinking' in msg and any(
        k in msg for k in ('invalid', 'unknown', 'unsupported', 'unexpected', 'not support')
    )


def anthropic_create(client, **kwargs):
    """统一 Anthropic messages.create：跳过 thinking 块，并显式关闭 thinking。

    返回 (resp, text)。调用方需要 usage / stop_reason 时用 resp。
    """
    payload = dict(kwargs)
    payload.setdefault('thinking', {'type': 'disabled'})
    try:
        resp = client.messages.create(**payload)
    except Exception as e:
        if payload.get('thinking') and _thinking_not_supported(e):
            payload.pop('thinking', None)
            resp = client.messages.create(**payload)
        else:
            raise
    text = extract_text(resp)
    _warn_if_truncated(payload.get('model') or '', resp, text)
    return resp, text


def _clean(key: str, fallback: str = '') -> str:
    """取配置并去空白；空值回退到 fallback。
    ★ 必须有这层——settings 表里可能存了空串，直接用会让 httpx 报
      'Request URL is missing an http:// or https:// protocol'。"""
    v = config.get_setting(key)
    v = (v or '').strip()
    return v or fallback


def create_chat(model, messages, system=None, max_tokens=2048, temperature=None):
    """统一接口,自动分发到 Anthropic 或 DeepSeek(OpenAI 兼容)。

    ★ v3: 分派优先级
       1. LLM_PROVIDER=deepseek → 强制走 _call_deepseek(打中转/DeepSeek 官方)
       2. LLM_PROVIDER=claude → 强制走 _call_anthropic(官方直连)
       3. 未设 provider → 按 model 前缀(claude-/anthropic- 走 Anthropic, 其他走 OpenAI)

    Args:
        model: 'claude-*' 走 Anthropic,'deepseek-*' 走 DS
        messages: [{'role': 'user'|'assistant', 'content': str}]
        system: str 或 None(简化版,不支持 blocks + cache_control)
        max_tokens: 输出上限
        temperature: None = provider 默认

    Returns:
        (raw_text: str, usage_info: dict {input_tokens, output_tokens})

    Raises:
        RuntimeError: provider 报错时抛出
    """
    model = (model or '').strip()
    provider = _clean('LLM_PROVIDER', '').lower()

    if not model:
        # 没传模型名时按当前 provider 猜一个合理默认
        model = ('deepseek-chat' if provider == 'deepseek'
                 else _clean('MODEL_JP_AUX', 'claude-haiku-4-5-20251001'))

    # ★ v3: Provider 明确指定时,尊重用户选择(中转场景关键)
    #   用户设 deepseek 就代表她想走 OpenAI 兼容接口(不管模型叫啥),
    #   避免 claude-* 前缀被强制劫持到官方 Anthropic。
    if provider == 'deepseek':
        return _call_deepseek(model, messages, system, max_tokens, temperature)
    if provider == 'claude':
        return _call_anthropic(model, messages, system, max_tokens, temperature)

    # ★ 未设 provider,按模型前缀分派(向下兼容旧用户)
    if model.startswith('claude-') or model.startswith('anthropic-'):
        return _call_anthropic(model, messages, system, max_tokens, temperature)
    # ★ deepseek / gemini / gemma / 其他 OpenAI 兼容接口都走同一条路
    #   （Gemini 提供 OpenAI 兼容层，base_url 指过去就能用）
    return _call_deepseek(model, messages, system, max_tokens, temperature)


def _call_anthropic(model, messages, system, max_tokens, temperature):
    api_key = _clean('ANTHROPIC_KEY')
    if not api_key:
        raise RuntimeError('ANTHROPIC_KEY 未配置,无法调用 Claude')
    client = anthropic_client(api_key)
    kwargs = {
        'model': model,
        'max_tokens': max_tokens,
        'messages': messages,
    }
    if system:
        kwargs['system'] = system
    if temperature is not None:
        kwargs['temperature'] = temperature
    resp, text = anthropic_create(client, **kwargs)
    usage = getattr(resp, 'usage', None)
    return text, {
        'input_tokens': getattr(usage, 'input_tokens', 0) if usage else 0,
        'output_tokens': getattr(usage, 'output_tokens', 0) if usage else 0,
        'provider': 'anthropic',
    }


def _call_deepseek(model, messages, system, max_tokens, temperature):
    api_key = _clean('DEEPSEEK_KEY')
    if not api_key:
        raise RuntimeError('DEEPSEEK_KEY 未配置,无法调用 DeepSeek')

    # ★ base_url 必须带协议
    base_url = _clean('DEEPSEEK_BASE_URL', DEFAULT_DEEPSEEK_BASE)
    check_base_url(base_url)

    payload_messages = []
    if system:
        payload_messages.append({'role': 'system', 'content': flatten_system(system)})
    payload_messages.extend(_for_openai(messages))

    payload = {
        'model': model,
        'messages': payload_messages,
        'max_tokens': max_tokens,
    }
    if temperature is not None:
        payload['temperature'] = temperature
    # 中转 Claude 时关掉 thinking，避免思考把 max_tokens 吃光。
    # 不支持该字段的中转会 400，下面再去掉重试一次。
    model_l = (model or '').lower()
    if model_l.startswith('claude') or model_l.startswith('anthropic'):
        payload['thinking'] = {'type': 'disabled'}

    url = f'{base_url.rstrip("/")}/chat/completions'
    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json',
    }
    try:
        resp = guarded_post(_http, url, headers=headers, json=payload, timeout=TIMEOUT)
        if (resp.status_code == 400 and payload.get('thinking')
                and 'thinking' in (resp.text or '').lower()):
            payload.pop('thinking', None)
            resp = guarded_post(_http, url, headers=headers, json=payload, timeout=TIMEOUT)
    except requests.RequestException as e:
        raise RuntimeError(f'DeepSeek 网络异常: {e}')

    body = resp.text.strip()
    # ★ 诊断：中转 API 出问题时把真实返回打出来，否则只能看到 JSONDecodeError 猜不到原因
    if resp.status_code != 200 or not body or body[0] not in '{[':
        print(f'[ai_client] ⚠️ 异常响应 model={model} url={base_url} '
              f'status={resp.status_code} ct={resp.headers.get("content-type")} '
              f'len={len(body)} body={clip(body)!r}')
        raise RuntimeError(
            f'中转 API 返回非 JSON (status={resp.status_code}, '
            f'model={model})')
    data = json.loads(body)
    try:
        choice = data['choices'][0]
        msg = choice.get('message', {})
        text = extract_content_blocks(msg.get('content') or '')
        finish = choice.get('finish_reason', '')

        # ★ 推理模型(deepseek-v4-flash 等)会先吐一大段 reasoning_content,
        #   思考把 max_tokens 吃光后 content 就空了 / 被截断。
        reasoning = msg.get('reasoning_content') or ''
        if reasoning and not text.strip():
            print(f'[ai_client] ⚠️ {model} 的 token 全被思考吃掉了'
                  f'(思考 {len(reasoning)} 字, 正文 0 字, finish={finish})'
                  f' → 请调大 max_tokens')
        elif finish in ('length', 'max_tokens'):
            print(f'[ai_client] ⚠️ {model} 输出被 max_tokens 截断'
                  f'(正文 {len(text)} 字{", 思考 " + str(len(reasoning)) + " 字" if reasoning else ""})'
                  f' → 请调大 max_tokens')
    except (KeyError, IndexError):
        raise RuntimeError(f'DeepSeek 响应结构异常: {json.dumps(data)[:300]}')
    usage = data.get('usage', {})
    return text, {
        'input_tokens': usage.get('prompt_tokens', 0),
        'output_tokens': usage.get('completion_tokens', 0),
        'finish_reason': finish,
        'provider': 'deepseek',
    }

# ═══════════════════════════════════════════════════════════════
#  角色主对话：同步 + 流式（route_chat / 主动消息用）
# ═══════════════════════════════════════════════════════════════

def flatten_system(system):
    """Anthropic 的 system blocks（带 cache_control）→ OpenAI 兼容接口用的纯文本。"""
    if isinstance(system, list):
        return '\n\n'.join(
            b.get('text', '') if isinstance(b, dict) else str(b) for b in system)
    return str(system)


def _text_only(messages):
    """多模态 content 降级成纯文本。不能看图的模型继续走这里。"""
    out = []
    for m in messages:
        c = m.get('content')
        if isinstance(c, list):
            texts = [b.get('text', '') for b in c
                     if isinstance(b, dict) and b.get('type') == 'text']
            c = '\n'.join(t for t in texts if t) or '[图片]'
        out.append({'role': m['role'], 'content': c})
    return out


def _with_images(messages):
    """Anthropic 的 image 块改成 OpenAI 的 image_url（data URL）。"""
    out = []
    for m in messages:
        content = m.get('content')
        if isinstance(content, list):
            parts = []
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get('type') == 'text':
                    parts.append({'type': 'text', 'text': block.get('text') or ''})
                elif block.get('type') == 'image':
                    source = block.get('source') or {}
                    data = source.get('data') or ''
                    media = source.get('media_type') or 'image/jpeg'
                    if data:
                        parts.append({
                            'type': 'image_url',
                            'image_url': {'url': f'data:{media};base64,{data}'},
                        })
            content = parts or '[图片]'
        out.append({'role': m.get('role'), 'content': content})
    return out


def _for_openai(messages):
    import capabilities
    if capabilities.vision_enabled():
        return _with_images(messages)
    return _text_only(messages)


def _resolve_main(model):
    """'main' / 'fast' → 当前配置里的真实模型名，返回 (provider, model)。"""
    provider = (_clean('LLM_PROVIDER', 'claude')).lower()
    if model == 'main':
        model = _clean('MODEL_MAIN')
    elif model == 'fast':
        model = _clean('MODEL_JP_AUX')
    if provider == 'deepseek':
        # 中转用设置页里专门填的模型名
        model = _clean('DEEPSEEK_MODEL') or model
    return provider, model


def chat_main(model, max_tokens, system_blocks, messages):
    """角色对话的一次完整调用。返回 (raw_text, response_or_usage)。"""
    provider, model = _resolve_main(model)
    if provider == 'deepseek':
        text, usage = _call_deepseek(model, messages, system_blocks, max_tokens, None)
        return (text or '').strip(), usage
    api_key = _clean('ANTHROPIC_KEY')
    if not api_key:
        raise RuntimeError('ANTHROPIC_KEY 未设置')
    resp, raw = anthropic_create(
        anthropic_client(api_key), model=model, max_tokens=max_tokens,
        system=system_blocks, messages=messages)
    return (raw or '').strip(), resp


def stream_main(model, max_tokens, system_blocks, messages):
    """流式版 chat_main：逐段 yield 文本增量。调用方自己拼完整原文。"""
    provider, model = _resolve_main(model)
    if provider == 'deepseek':
        yield from _stream_openai(model, messages, system_blocks, max_tokens)
        return
    api_key = _clean('ANTHROPIC_KEY')
    if not api_key:
        raise RuntimeError('ANTHROPIC_KEY 未设置')
    client = anthropic_client(api_key)
    kwargs = dict(model=model, max_tokens=max_tokens, system=system_blocks,
                  messages=messages, thinking={'type': 'disabled'})
    try:
        stream_cm = client.messages.stream(**kwargs)
        stream = stream_cm.__enter__()
    except Exception as e:
        if not _thinking_not_supported(e):
            raise
        kwargs.pop('thinking', None)
        stream_cm = client.messages.stream(**kwargs)
        stream = stream_cm.__enter__()
    try:
        for text in stream.text_stream:
            if text:
                yield text
    finally:
        stream_cm.__exit__(None, None, None)


def _stream_openai(model, messages, system, max_tokens):
    api_key = _clean('DEEPSEEK_KEY')
    if not api_key:
        raise RuntimeError('DEEPSEEK_KEY 未配置,无法调用 DeepSeek')
    base_url = _clean('DEEPSEEK_BASE_URL', DEFAULT_DEEPSEEK_BASE)
    check_base_url(base_url)
    payload = {
        'model': model,
        'messages': ([{'role': 'system', 'content': flatten_system(system)}] if system else [])
                    + _for_openai(messages),
        'max_tokens': max_tokens,
        'stream': True,
    }
    resp = guarded_post(_http, f'{base_url.rstrip("/")}/chat/completions',
                        headers={'Authorization': f'Bearer {api_key}',
                                 'Content-Type': 'application/json'},
                        json=payload, stream=True, timeout=TIMEOUT)
    try:
        if resp.status_code != 200:
            raise RuntimeError(f'中转 API 流式请求失败 (status={resp.status_code}, '
                               f'model={model})')
        resp.encoding = 'utf-8'   # SSE 常不带 charset，requests 会误判成 latin-1，日文全乱码
        for line in resp.iter_lines(decode_unicode=True):
            if not line or not line.startswith('data:'):
                continue
            data = line[5:].strip()
            if data == '[DONE]':
                break
            try:
                delta = json.loads(data)['choices'][0].get('delta') or {}
            except (ValueError, KeyError, IndexError):
                continue
            text = extract_content_blocks(delta.get('content') or '')
            if text:
                yield text
    finally:
        resp.close()
