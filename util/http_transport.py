"""Keep classroom LAN traffic out of system and environment HTTP proxies."""
from ipaddress import ip_address
from urllib.parse import urlsplit


def is_local_server_url(url: str) -> bool:
    host = (urlsplit(url).hostname or '').lower()
    if host == 'localhost' or host.endswith(('.localhost', '.local')):
        return True
    try:
        address = ip_address(host)
    except ValueError:
        return False
    return not (address.is_unspecified or address.is_multicast) and (
        address.is_private or address.is_loopback or address.is_link_local
    )


def request_options(url: str) -> dict:
    """Bypass proxies per request, preserving session settings and TLS checks."""
    if is_local_server_url(url):
        return {'proxies': {'http': None, 'https': None, 'all': None}}
    return {}
