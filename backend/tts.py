"""TTS 合成（Fish Audio）

FISH_KEY / FISH_VOICE_ID 运行时读 config.get_setting()，App 设置页改完立刻生效。

★ 并发：以前全局只允许 1 个 TTS 请求在外面跑（所有用户排一个队），
  一条回复 3 段语音也是一段一段串行合成。现在：
  - FISH_CONCURRENCY（默认 4）控制全服同时在途的 Fish 请求数，按自己的套餐上限调；
  - 一条回复的几段语音并行合成（synth_many / submit）。
"""
import base64
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import config
from ai_client import http


def max_chars() -> int:
    try:
        limit = int(os.environ.get('TTS_MAX_CHARS', '300'))
    except (TypeError, ValueError):
        return 300
    return limit if limit > 0 else 300


def _cfg(key: str, fallback: str = '') -> str:
    """取配置并去空白；空值回退到 fallback。"""
    v = config.get_setting(key)
    v = (v or '').strip()
    return v or fallback


# ═══════════════════════════════════════
#  TTS: Fish Audio
# ═══════════════════════════════════════
#
# ★ 声音稳定性参数（解决"偶尔变成陌生声音 / 念出怪声"）：
#   - TTS_TEMPERATURE 越低 → 越贴克隆源、越稳定（但太低会偏平淡）
#   - 0.5 偏高，长句容易漂走；0.4 更稳；还漂就降到 0.3
TTS_TEMPERATURE = 0.4
TTS_TOP_P       = 0.7

# ★ Fish Audio 模型选择(通过 HTTP header 传)
#   常见 model ID(以 Fish 官方文档为准,不同账号可能不同):
#   - speech-1.5 / speech-1.6:老一代,便宜
#   - s1:v2 主力,质量好
#   - s1-mini:s1 的低成本版
#   - s2.1-pro / speech-2.1-pro:新的 pro 档
#   可以用环境变量 FISH_MODEL 覆盖
FISH_MODEL = os.environ.get('FISH_MODEL', 's2 Pro')


# ★ 情绪 → 语速 + 音量映射
#   Fish Audio 是语音克隆,没有原生情绪合成能力,但可以用 speed+volume 模拟一部分情绪感。
#   speed:  越大越快(1.0 = 慢, 1.15 = 参考声, 1.5 = 快)
#   volume: 相对分贝(0 = 参考声,正数更响,负数更轻)
#
#   ★ v2 修正:愤怒/激动之类高唤醒情绪必须【快+响】,不是【慢+响】——
#     慢+响在人耳里是"严肃/凝重/温柔",不是"愤怒"。
EMOTION_PROSODY = {
    '平静': (1.15, 0),
    '温柔': (1.00, -2),
    '悲伤': (1.00, -4),
    '认真': (1.15, 1),
    '疑惑': (1.15, 0),
    '开心': (1.30, 2),
    '调皮': (1.30, 2),
    '自信': (1.20, 2),
    '嘲讽': (1.25, 2),
    '激动': (1.45, 5),
    '愤怒': (1.30, 8),   # 明显快 + 明显响,和"温柔"形成 30% 语速差 + 8dB 音量差
}


def fish_tts(text: str, emotion: str = '平静', voice_id: str = None) -> bytes:
    # ★ 运行时取 key —— App 设置页改完立刻生效
    fish_key = _cfg('FISH_KEY')
    if not fish_key:
        raise Exception('FISH_KEY 未配置')

    # ★ 修:去掉开头的省略号/连续句号,Fish 会把它读成怪声
    #   开头的 "。。。。。。" / "……" / "..." / "・・・" → 静音处理
    #   长句中间的省略号保留(Fish 会自然停顿,不会发怪声)
    import re as _re
    text = _re.sub(r'^\s*[。．\.…・]{2,}\s*', '', text).strip()
    if not text:
        # 整条内容全是省略号,合成一段极短的空气 —— 直接抛异常让上层跳过
        raise Exception('TTS 内容为空(全是省略号)')

    # ★ 不再往文字里塞 tag —— Fish 会念出来。只保留 "。 " 做暖场,避开首字被切
    final_text = f'。 {text}'

    text_len = len(text)
    if text_len < 15:
        chunk_length = 100
    elif text_len < 30:
        chunk_length = 150
    else:
        chunk_length = 200

    actual_voice_id = (voice_id or '').strip() or _cfg('FISH_VOICE_ID')
    if not actual_voice_id:
        raise Exception('voice_id 缺失（角色和全局默认都没设置）')

    speed, volume = EMOTION_PROSODY.get(emotion, (1.15, 0))

    from net_guard import guarded_post
    response = guarded_post(http(),
        'https://api.fish.audio/v1/tts',
        headers={
            'Authorization': f'Bearer {fish_key}',
            'Content-Type': 'application/json',
            'model': FISH_MODEL,   # ★ 指定用哪个模型
        },
        json={
            'text': final_text,
            'reference_id': actual_voice_id,
            'format': 'mp3',
            'latency': 'normal',
            'chunk_length': chunk_length,
            'temperature': TTS_TEMPERATURE,
            'top_p': TTS_TOP_P,
            'mp3_bitrate': 128,
            'prosody': {
                'speed': speed,
                'volume': volume,
            },
        },
        stream=True,
        timeout=60,
    )
    if response.status_code != 200:
        raise Exception(f'Fish Audio error: {response.status_code}')
    return b''.join(response.iter_content(chunk_size=4096))


# ★ 全服同时在途的 Fish 请求上限 + 撞 429 自动等待重试
def _concurrency():
    try:
        return max(1, int(os.environ.get('FISH_CONCURRENCY', '4')))
    except ValueError:
        return 4


_TTS_LOCK = threading.Semaphore(_concurrency())
_POOL = ThreadPoolExecutor(max_workers=max(8, _concurrency() * 2),
                           thread_name_prefix='tts')

def tts_to_b64(text: str, emotion: str, voice_id: str = None) -> str:
    if len(text or '') > max_chars():
        print(f'[TTS fail] 超过 {max_chars()} 字，未调用 Fish')
        return ''
    for attempt in range(5):
        try:
            with _TTS_LOCK:
                audio_bytes = fish_tts(text, emotion, voice_id)
            return base64.b64encode(audio_bytes).decode()
        except Exception as e:
            msg = str(e)
            if '429' in msg and attempt < 2:
                time.sleep(1.5 * (attempt + 1))   # 等 1.5s / 3s 再试
                continue
            # ★ 401 是 key 无效，重试也没用，直接返回
            if '401' in msg:
                print(f'[TTS fail] key 无效（401）——请在 App 设置页填写完整的 Fish Key')
                return ''
            print(f'[TTS fail] {e}')
            return ''
    return ''


def submit(text: str, emotion: str, voice_id: str = None, fn=None):
    """后台合成一段，返回 Future（结果是 base64 字符串，失败为 ''）。"""
    return _POOL.submit(fn or tts_to_b64, text, emotion, voice_id)


def synth_many(texts, emotion: str, voice_id: str = None, fn=None):
    """并行合成多段，按原顺序返回 base64 列表。总耗时≈最慢那一段，而不是加起来。"""
    futures = [submit(t, emotion, voice_id, fn) for t in texts]
    return [f.result() for f in futures]
