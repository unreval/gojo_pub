"""统一 LLM 调用入口（简单字符串版）—— 实际请求全部走 ai_client。

配置走 config.get_setting()，所以在 App 设置页改完 key/provider，
下一次调用立刻生效，不用重启服务。
"""
import config
from ai_client import _call_anthropic, _call_deepseek


class LLMError(Exception):
    pass


def _clean(key: str, fallback: str = '') -> str:
    v = (config.get_setting(key) or '').strip()
    return v or fallback


def call_llm(system_prompt: str, messages: list, max_tokens: int = 1500,
             temperature: float = 0.8, prefer_fast: bool = False) -> str:
    """prefer_fast=True 用便宜的小模型（记忆提取、日记生成等后台任务）"""
    try:
        if _clean('LLM_PROVIDER', 'claude').lower() == 'deepseek':
            text, _ = _call_deepseek(_clean('DEEPSEEK_MODEL', 'deepseek-chat'), messages,
                                     system_prompt, max_tokens, temperature)
        else:
            model = (_clean('MODEL_JP_AUX', 'claude-haiku-4-5-20251001') if prefer_fast
                     else _clean('MODEL_MAIN', 'claude-sonnet-4-5-20250929'))
            text, _ = _call_anthropic(model, messages, system_prompt, max_tokens, temperature)
        return text or ''
    except Exception as e:
        raise LLMError(f'LLM 调用失败：{e}')


def supports_vision() -> bool:
    """和 capabilities.vision_enabled 是同一个判断。"""
    import capabilities
    return capabilities.vision_enabled()
