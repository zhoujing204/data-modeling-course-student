from contextlib import nullcontext
from email.message import Message
import json
from types import SimpleNamespace

import pytest

from util import server_health


@pytest.mark.parametrize('url,local', [('http://172.20.10.2:8000', True),
                                     ('http://127.0.0.1:8000', True),
                                     ('https://lab.example.edu', False)])
def test_health_uses_direct_connection_only_for_local_servers(tmp_path, monkeypatch, url, local):
    config = tmp_path / 'client_config.json'
    config.write_text(json.dumps({'server_url': url}))
    headers = Message()
    headers['Content-Type'] = 'application/json'
    response = SimpleNamespace(status=200, headers=headers, read=lambda: b'{"status":"ready"}')
    routes = []

    def open_direct(request, timeout):
        routes.append('direct')
        assert request.full_url == url + '/health/ready'
        return nullcontext(response)

    def opener(handler):
        assert handler.proxies == {}
        return SimpleNamespace(open=open_direct)

    def open_default(request, timeout):
        routes.append('default')
        return nullcontext(response)

    monkeypatch.setattr(server_health, 'build_opener', opener)
    monkeypatch.setattr(server_health, 'urlopen', open_default)
    result = server_health.check_server_health(config)
    assert result['healthy'] is True
    assert result['response'] == {'status': 'ready'}
    assert routes == ['direct' if local else 'default']
