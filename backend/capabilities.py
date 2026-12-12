"""登录用户能看到的能力开关。只返回布尔值，不带密钥和地址。"""
import time
from urllib.parse import urlsplit

_VISION_TTL = 24 * 60 * 60
# (base_url, model) -> (monotonic 到期时间, 能不能看图)。只缓存查到的结果。
_vision_cache = {}


def clear_vision_cache():
    _vision_cache.clear()


def _configured(key: str) -> bool:
    import config
    return bool((config.get_setting(key) or '').strip())


def _host(url: str) -> str:
    return (urlsplit(url or '').hostname or '').lower().rstrip('.')


def _provider() -> str:
    import config
    return (config.get_setting('LLM_PROVIDER') or 'claude').strip().lower()


def _deepseek_base() -> str:
    import config
    return (config.get_setting('DEEPSEEK_BASE_URL') or '').strip() or 'https://api.deepseek.com'


def _models_url(base: str) -> str:
    root = base.rstrip('/')
    if root.endswith('/v1'):
        return root + '/models'
    return 'https://openrouter.ai/api/v1/models'


def _fetch_openrouter_index(base: str, api_key: str):
    """成功时返回 {模型 id: 是否含 image}。请求失败返回 None，不写入缓存。"""
    import requests
    from net_guard import guarded_get
    response = guarded_get(
        requests.Session(),
        _models_url(base),
        headers={'Authorization': 'Bearer ' + api_key},
        timeout=10,
    )
    try:
        if response.status_code != 200:
            return None
        payload = response.json()
    except Exception:
        return None
    finally:
        response.close()
    index = {}
    for item in payload.get('data') or []:
        if not isinstance(item, dict):
            continue
        model_id = item.get('id')
        architecture = item.get('architecture') if isinstance(item.get('architecture'), dict) else {}
        modalities = architecture.get('input_modalities') or []
        if isinstance(model_id, str):
            index[model_id] = 'image' in modalities
    return index


def _openrouter_sees_image(base: str, api_key: str, model: str) -> bool:
    now = time.monotonic()
    cached = _vision_cache.get((base, model))
    if cached and cached[0] > now:
        return cached[1]
    try:
        index = _fetch_openrouter_index(base, api_key)
    except Exception:
        return False
    if index is None:
        return False
    sees = bool(index.get(model))
    _vision_cache[(base, model)] = (now + _VISION_TTL, sees)
    return sees


def vision_enabled() -> bool:
    """当前主模型能不能看图。/app/config 和 /chat/image 都用这个。

    claude：模型能看图，并且配了 ANTHROPIC_KEY。
    OpenRouter：查模型列表里的 input_modalities，有 image 才行；key 用 DEEPSEEK_KEY。
    DeepSeek 官方和其他地址：不能看图。查不到、请求失败，都当作不能看图。
    """
    import config
    if _provider() == 'claude':
        return _configured('ANTHROPIC_KEY')
    if _provider() != 'deepseek':
        return False
    base = _deepseek_base()
    host = _host(base)
    if host != 'openrouter.ai':
        return False
    if not _configured('DEEPSEEK_KEY'):
        return False
    model = (config.get_setting('DEEPSEEK_MODEL') or '').strip()
    if not model:
        return False
    return _openrouter_sees_image(base, config.get_setting('DEEPSEEK_KEY').strip(), model)


def tts_enabled() -> bool:
    """配了 Fish key。"""
    return _configured('FISH_KEY')


def client_config() -> dict:
    return {'vision': vision_enabled(), 'tts': tts_enabled()}
