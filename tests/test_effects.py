import json
from PIL import Image

from streamdeckpro.effects import Effects, preview, scene

PLUS = {'buttons': 8, 'button_layout': (4, 2), 'touchscreen': {'zones': 4}}
MINI = {'buttons': 6, 'button_layout': (3, 2), 'touchscreen': None}


def test_preview():
    assert preview(['App', 0, '', 'Message', '<b>hello</b>']) == 'Message · hello'
    assert not preview([])
    assert len(preview(['App', 0, '', 'x' * 200, ''])) <= 100


def test_disabled_and_status(tmp_path):
    image = Image.new('RGB', (80, 80))
    fx = Effects(tmp_path)
    assert not fx.tick(MINI, 1)
    assert fx.paint(image, 1) is image
    (tmp_path / '.deck-effects.json').write_text(json.dumps({'tiles': {'2': 'tasks'}}))
    (tmp_path / '.deck-status.json').write_text('{"tasks":"3 left"}')
    assert fx.tick(MINI, 2)
    assert fx.paint(image, 2).getbbox()
    assert fx.paint(image, 1) is image
    assert not fx.tick(MINI, 3)


def test_art_and_expiry(tmp_path):
    fx = Effects(tmp_path)
    (tmp_path / '.deck-effects.json').write_text('{"art":"aurora","motion":true}')
    assert fx.tick(PLUS, 1)
    image = Image.new('RGB', (120, 120))
    assert fx.paint(image, 1).tobytes() != fx.paint(image, 2).tobytes()
    assert fx.paint(Image.new('RGB', (800, 100)), 0).getbbox()
    assert fx.tick(PLUS, 2)
    assert scene('sunset', (480, 240), 0).size == (480, 240)


def test_status_requests(monkeypatch, tmp_path):
    from streamdeckpro import effects
    monkeypatch.setattr(effects, 'URL_FILE', tmp_path / 'urls.json')
    calls = []

    class Fake:
        status = 200

        def __init__(self, host, port, timeout):
            self.host = host

        def request(self, verb, path, headers):
            calls.append((self.host, verb, path))
            self.path = path

        def getresponse(self):
            return self

        def read(self, limit):
            if self.path == '/api/checklists':
                return b'{"data":[{"id":7,"unchecked_items_count":3},{"id":8,"unchecked_items_count":0}]}'
            return b'{"state":"on"}'

        def close(self):
            pass

    monkeypatch.setattr(effects, 'HTTPSConnection', Fake)
    monkeypatch.setenv('SDP_HA_URL', 'https://ha.example')
    monkeypatch.setenv('SDP_HA_TOKEN', 'test')
    monkeypatch.setenv('SDP_TODIZZLE_TOKEN', 'test')
    fx = Effects(tmp_path)
    fx.poll_states(['ha:light.office', 'todizzle:7', 'todizzle:8'])
    assert fx.states == {'ha:light.office': 'on', 'todizzle:7': '3 left', 'todizzle:8': '0 left'}
    assert calls == [('ha.example', 'GET', '/api/states/light.office'),
                     ('todizzle.life', 'GET', '/api/checklists')]


def test_notification_clears_on_key_only_deck(tmp_path, monkeypatch):
    import sys
    monkeypatch.setattr(sys, 'platform', 'linux')
    fx = Effects(tmp_path)
    fx.retry = 100
    fx.pending = 'Sample notification'
    (tmp_path / '.deck-effects.json').write_text('{"notifications":true}')
    image = Image.new('RGB', (80, 80))
    assert fx.tick(MINI, 1)
    assert fx.paint(image, 1).getbbox()
    assert fx.tick(MINI, 5)
    assert fx.paint(image, 1) is image
    assert not fx.message


def test_local_service_urls(tmp_path, monkeypatch):
    from streamdeckpro import effects
    monkeypatch.setattr(effects, 'URL_FILE', tmp_path / 'urls.json')
    monkeypatch.setenv('SDP_HA_URL', 'https://fallback.example')
    assert effects.service_urls()['ha'] == 'https://fallback.example'
    assert effects.service_urls()['todizzle'] == 'https://todizzle.life'
    effects.URL_FILE.write_text('{"ha":"https://home.example:8123","todizzle":"https://tasks.example"}')
    assert effects.service_urls() == {'ha': 'https://home.example:8123', 'todizzle': 'https://tasks.example'}
    for bad in ['http://home.example', 'https://user@host', 'https://host/api', 'https://host?key=x']:
        try:
            effects.fetch(effects.urlsplit(bad), '/api', 'fake')
        except ValueError:
            continue
        raise AssertionError(bad)


def test_http_home_assistant(tmp_path, monkeypatch):
    from streamdeckpro import effects
    from unittest.mock import Mock
    http = Mock()
    http.return_value.getresponse.return_value.status = 200
    http.return_value.getresponse.return_value.read.return_value = b'{"state":"on"}'
    monkeypatch.setattr(effects, 'HTTPConnection', http, raising=False)
    monkeypatch.setattr('socket.gethostbyname', lambda host: '192.168.10.20')
    monkeypatch.setenv('SDP_HA_TOKEN', 'fake')
    fx = Effects(tmp_path)
    key = 'ha:switch.desk'
    urls = {'ha': 'http://ha.example.lan:8123'}
    fx.poll_states([key], urls)
    assert fx.states[key] == 'on'
    http.assert_called_once_with('192.168.10.20', 8123, timeout=4)
    assert http.return_value.request.call_args.args == ('GET', '/api/states/switch.desk')
    monkeypatch.setattr('socket.gethostbyname', lambda host: '8.8.8.8')
    fx.poll_states([key], urls)
    assert fx.states[key] == 'Offline'
    assert http.call_count == 1


def test_zone_fade_and_restore(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.platform', 'linux')
    fx = Effects(tmp_path)
    fx.retry = 100
    fx.pending = 'Message from a friend'
    (tmp_path / '.deck-effects.json').write_text('{"notifications":true,"placement":"zone-2","fade":true}')
    strip = Image.new('RGB', (800, 100))
    assert fx.tick(PLUS, 1)
    assert fx.tick(PLUS, 1.15)
    partial = fx.paint(strip, 0)
    assert partial.getbbox() and partial.getbbox()[0] >= 200 and partial.getbbox()[2] <= 400
    assert not fx.paint(Image.new('RGB', (120, 120)), 1).getbbox()
    fx.tick(PLUS, 2)
    assert max(fx.paint(strip, 0).getextrema()) > max(partial.getextrema())
    fx.tick(PLUS, 4.85)
    assert fx.paint(strip, 0).tobytes() == partial.tobytes()
    assert fx.tick(PLUS, 5)
    assert fx.paint(strip, 0) is strip


def test_notification_destinations(tmp_path):
    fx = Effects(tmp_path)
    fx.profile = PLUS
    fx.message = 'Hello'
    fx.opacity = 1
    for location, targets in [('key-3', [3]), ('keys', range(1, 9)), ('strip', [0]), ('deck', range(9))]:
        fx.settings = {'placement': location}
        for key in range(9):
            base = Image.new('RGB', (120, 120) if key else (800, 100))
            assert bool(fx.paint(base, key).getbbox()) == (key in targets)


def test_frame_pacing(tmp_path):
    fx = Effects(tmp_path)
    assert fx.interval == .5
    (tmp_path / '.deck-effects.json').write_text('{"art":"sunset","motion":true,"fps":20,"speed":0.5}')
    fx.tick(PLUS, 1)
    assert fx.interval == .05
    fx.tick(PLUS, 1.2)
    assert abs(fx.phase - .045) < .0001


def test_animation_cache_refreshes_edited_keys(monkeypatch):
    from unittest.mock import Mock
    from streamdeckpro import daemon
    app = daemon.StreamDeckDaemon()
    deck = Mock()
    deck.key_count.return_value = 6
    app.device.deck = deck
    app.device.device_profile = dict(MINI, button_size=(80, 80))
    render = Mock(return_value=Image.new('RGB', (80, 80)))
    monkeypatch.setattr(daemon.rendering, 'render_button', render)
    app.redraw_all()
    app.redraw_all(animation=True)
    assert render.call_count == deck.set_key_image.call_count == 6
    render.return_value = Image.new('RGB', (80, 80), 'red')
    app.redraw_all({'button-3'})
    assert render.call_count == deck.set_key_image.call_count == 7
    assert deck.set_key_image.call_args.args[0] == 2
