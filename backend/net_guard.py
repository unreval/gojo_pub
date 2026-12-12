"""模型服务地址只允许 https，并且主机名必须在白名单里。"""
import os
from urllib.parse import urlsplit

DEFAULT_HOSTS = 'api.anthropic.com,openrouter.ai,api.deepseek.com,api.fish.audio'


class UrlRejected(ValueError):
    pass


def allowed_hosts():
    raw = os.environ.get('ALLOWED_API_HOSTS', DEFAULT_HOSTS)
    return {item.strip().lower().rstrip('.') for item in raw.split(',') if item.strip()}


def check_base_url(url: str) -> str:
    """https、主机在白名单内、URL 里不能带用户名或密码。"""
    text = (url or '').strip()
    parts = urlsplit(text)
    host = (parts.hostname or '').lower().rstrip('.')
    if parts.scheme != 'https' or not host:
        raise UrlRejected('base url must be https')
    if parts.username is not None or parts.password is not None:
        raise UrlRejected('base url must not contain userinfo')
    if host not in allowed_hosts():
        raise UrlRejected('base url host is not allowed')
    return text


def _guarded(session, method, url, **kwargs):
    """出站请求不跟随跳转。3xx 当作错误。"""
    check_base_url(url)
    kwargs['allow_redirects'] = False
    response = getattr(session, method)(url, **kwargs)
    if 300 <= response.status_code < 400:
        response.close()
        raise RuntimeError(f'拒绝跳转 {response.status_code}')
    return response


def guarded_post(session, url, **kwargs):
    return _guarded(session, 'post', url, **kwargs)


def guarded_get(session, url, **kwargs):
    return _guarded(session, 'get', url, **kwargs)
