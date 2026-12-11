"""客户端 IP。只有直连方落在可信代理网段里时，才相信 X-Forwarded-For。"""
import ipaddress
import os

DEFAULT_CIDRS = '10.0.0.0/8,172.16.0.0/12,192.168.0.0/16'


def _networks():
    raw = os.environ.get('TRUSTED_PROXY_CIDRS', DEFAULT_CIDRS)
    nets = []
    for item in raw.split(','):
        item = item.strip()
        if not item:
            continue
        nets.append(ipaddress.ip_network(item, strict=False))
    return nets


def client_ip(request) -> str:
    host = ''
    if request.client is not None:
        host = request.client.host or ''
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host or 'unknown'
    if not any(ip in net for net in _networks()):
        return host
    forwarded = (request.headers.get('x-forwarded-for') or '').split(',')[0].strip()
    return forwarded or host
