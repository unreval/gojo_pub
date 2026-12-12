"""聊天正文默认不进日志。只有 LOG_CHAT_TEXT=1 时才按原来的上限截一段。"""
import os


def clip(text, limit=40) -> str:
    if os.environ.get('LOG_CHAT_TEXT') != '1':
        return ''
    if text is None:
        return ''
    value = text if isinstance(text, str) else str(text)
    return value[:limit]
