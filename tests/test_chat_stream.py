"""流式聊天：边收边解析的气泡必须和整段解析结果一致；坏流要能走 replace 兜底。
不连数据库、不调用任何外部接口。"""
import json
import time

import pytest

REPLY = {
    'emotion': '温柔',
    'messages': [
        {'jp': 'うん。', 'zh': '嗯。'},                     # 极短句，要并到下一句
        {'jp': '今日はよく頑張ったね、えらいよ', 'zh': '今天很努力了，真棒'},
        {'jp': '「括弧」と {波括弧} も平気', 'zh': '带 {花括号} 和 "引号" 也没事'},
    ],
}
RAW = json.dumps(REPLY, ensure_ascii=False)


@pytest.mark.parametrize('step', [1, 2, 3, 7, 50, len(RAW)])
def test_parser_matches_finalize(step):
    import route_chat as rc
    from utils import finalize_user_messages

    p = rc._StreamParser()
    out = []
    for i in range(0, len(RAW), step):
        out += p.feed(RAW[i:i + step])
    out += p.close()
    assert rc._same_msgs([m for _, m in out], finalize_user_messages(REPLY['messages']))
    assert p.emotion == '温柔'


def _ctx():
    return {'user_text': 'hi', 'user_id': 'u', 'character_id': 'c',
            'char': {'voice_id': 'v'}, 'total_days': 3, 'short_memories': [],
            'messages': [], 'system_blocks': [], 'last_visible': ''}


def _patch(monkeypatch, rc):
    monkeypatch.setattr(rc, '_prepare_turn', lambda data: (_ctx(), None))
    monkeypatch.setattr(rc, '_finish_turn', lambda ctx, result, msgs=None, tts_enabled=True:
                        {'emotion': result['emotion'], 'messages': msgs, 'total_days': 3})
    monkeypatch.setattr(rc, 'tts_to_b64', lambda t, e, v: (time.sleep(0.05), 'A:' + t)[1])


def test_stream_happy_path(monkeypatch):
    import route_chat as rc
    _patch(monkeypatch, rc)
    monkeypatch.setattr(rc, '_stream_json',
                        lambda *a: (RAW[i:i + 5] for i in range(0, len(RAW), 5)))
    events = []
    rc._stream_turn({'text': 'hi'}, lambda e, p: events.append((e, p)))
    names = [e for e, _ in events]
    assert names.count('message') == 2 and names.count('audio') == 2
    assert 'replace' not in names and names[-1] == 'done'
    assert names.index('message') < names.index('audio')
    assert all('audio_b64' not in m for m in events[-1][1]['messages'])


def test_broken_stream_falls_back_with_replace(monkeypatch):
    import route_chat as rc
    _patch(monkeypatch, rc)
    monkeypatch.setattr(rc, '_stream_json',
                        lambda *a: iter(['{"emotion":"平静","messages":[{"jp":"こんにちは、元気？', '"}']))
    monkeypatch.setattr(rc, '_create_json', lambda *a: (RAW, None))
    events = []
    rc._stream_turn({'text': 'hi'}, lambda e, p: events.append((e, p)))
    names = [e for e, _ in events]
    assert names[0] == 'replace' and names[-1] == 'done'
    assert names.count('audio') == 2


def test_busy_character_ends_with_done(monkeypatch):
    import route_chat as rc
    monkeypatch.setattr(rc, '_prepare_turn', lambda data: (None, ({'busy': True}, 200)))
    events = []
    rc._stream_turn({'text': 'hi'}, lambda e, p: events.append((e, p)))
    assert events == [('done', {'busy': True})]
