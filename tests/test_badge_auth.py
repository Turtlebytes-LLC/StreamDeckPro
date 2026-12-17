from unittest.mock import Mock

import pytest

from streamdeckpro import badge_auth as auth, effects


@pytest.fixture
def wallet(monkeypatch):
    secret = Mock()
    entries = {}
    secret.password_store_sync.side_effect = lambda _, attrs, collection, label, token, cancel: entries.update({tuple(attrs.items()): token}) or True
    secret.password_lookup_sync.side_effect = lambda _, attrs, cancel: entries.get(tuple(attrs.items()))
    secret.password_clear_sync.side_effect = lambda _, attrs, cancel: entries.pop(tuple(attrs.items()), None)
    monkeypatch.setattr(auth, 'wallet', lambda: (secret, None))
    monkeypatch.delenv('SDP_HA_TOKEN', raising=False)
    return secret


def test_origin_binding_and_removal(wallet):
    server = 'http://ha.example.lan:8123'
    assert auth.manage('save', 'ha', server, 'fake')['success']
    assert auth.token_for('ha', server) == 'fake'
    assert auth.manage('status', 'ha', server) == {'success': True, 'saved': True}
    assert auth.manage('status', 'ha', 'https://other.example')['saved'] is False
    auth.manage('remove', 'ha', server)
    with pytest.raises(auth.BadgeError, match='Token'):
        auth.token_for('ha', server)


@pytest.mark.parametrize('status,label', [(401, 'Auth'), (403, 'Auth'), (404, 'Missing'), (503, 'Offline')])
def test_connection(wallet, monkeypatch, status, label):
    conn = Mock()
    conn.return_value.getresponse.return_value.status = status
    monkeypatch.setattr(effects, 'HTTPSConnection', conn)
    result = auth.manage('test', 'ha', 'https://ha.example', 'fake', 'switch.desk')
    assert result == {'success': False, 'message': label}
    wallet.password_store_sync.assert_not_called()


def test_daemon_uses_saved_token_and_reports_removal(wallet, tmp_path, monkeypatch):
    conn = Mock()
    conn.return_value.getresponse.return_value.status = 200
    conn.return_value.getresponse.return_value.read.return_value = b'{"state":"on"}'
    monkeypatch.setattr(effects, 'HTTPSConnection', conn)
    server = 'https://ha.example'
    key = 'ha:switch.desk'
    fx = effects.Effects(tmp_path)
    auth.manage('save', 'ha', server, 'fake')
    fx.poll_states([key], {'ha': server})
    assert fx.states[key] == 'on'
    assert conn.return_value.request.call_args.kwargs['headers']['Authorization'] == 'Bearer fake'
    auth.manage('remove', 'ha', server)
    fx.poll_states([key], {'ha': server})
    assert fx.states[key] == 'Token'
    assert conn.call_count == 1
