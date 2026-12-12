"""登录用户能看到的能力开关。只返回布尔值，不带密钥和地址。"""


def _configured(key: str) -> bool:
    import config
    return bool((config.get_setting(key) or '').strip())


def vision_enabled() -> bool:
    """当前主模型能看图，并且已经配了 Anthropic key。"""
    import llm
    return bool(llm.supports_vision() and _configured('ANTHROPIC_KEY'))


def tts_enabled() -> bool:
    """配了 Fish key。"""
    return _configured('FISH_KEY')


def client_config() -> dict:
    return {'vision': vision_enabled(), 'tts': tts_enabled()}
