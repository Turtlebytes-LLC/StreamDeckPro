"""Simulate non-Plus models through FakeDeck: the daemon must adapt, not crash.

These tests exercise controls on Mini, MK.2, XL and Neo without physical devices.
"""

from types import SimpleNamespace

import pytest

from streamdeckpro import config
from streamdeckpro.device import DeviceConnection
from streamdeckpro.events import EventDispatcher
from streamdeckpro.daemon import StreamDeckDaemon
from conftest import FakeDeck

P = config.DEVICE_PROFILES


# --- device profile detection ------------------------------------------------

@pytest.mark.parametrize("deck_type,buttons,dials,has_touch", [
    ("Stream Deck Mini", 6, 0, False),
    ("Stream Deck MK.2", 15, 0, False),
    ("Stream Deck XL", 32, 0, False),
    ("Stream Deck Plus", 8, 4, True),
    ("Stream Deck Neo", 8, 0, True),
])
def test_get_device_profile(deck_type, buttons, dials, has_touch):
    dc = DeviceConnection(config)
    name, profile = dc.get_device_profile(deck_type)
    assert profile["buttons"] == buttons
    assert profile["dials"] == dials
    assert bool(profile.get("touchscreen")) is has_touch


def test_unknown_device_uses_default():
    dc = DeviceConnection(config)
    name, profile = dc.get_device_profile("Elgato Frobnicator 9000")
    assert profile == config.DEFAULT_PROFILE


# --- event setup adapts ------------------------------------------------------

def test_dialless_touchless_model_has_no_touch_zones():
    cfg = SimpleNamespace(BUTTONS_DIR=None, DIALS_DIR=None, TOUCH_DIR=None)
    ev = EventDispatcher(cfg, lambda s, d: None)
    ev.setup_touch_zones(P["Stream Deck Mini"])
    assert ev.touch_zones == []


def test_plus_model_has_four_touch_zones():
    cfg = SimpleNamespace(BUTTONS_DIR=None, DIALS_DIR=None, TOUCH_DIR=None)
    ev = EventDispatcher(cfg, lambda s, d: None)
    ev.setup_touch_zones(P["Stream Deck Plus"])
    assert len(ev.touch_zones) == 4


# --- daemon rendering skips absent hardware ----------------------------------

def _daemon_with(deck_type, keys, profile):
    d = StreamDeckDaemon()
    d.device.deck = FakeDeck(deck_type=deck_type, keys=keys)
    d.device.device_profile = profile
    d.device.device_connected = True
    return d


def test_touchless_model_skips_touchscreen_render():
    d = _daemon_with("Stream Deck Mini", 6, P["Stream Deck Mini"])
    d.update_touchscreen()
    assert d.device.deck.calls_named("set_touchscreen_image") == []


def test_touchscreen_model_renders_touchscreen():
    d = _daemon_with("Stream Deck Plus", 8, P["Stream Deck Plus"])
    d.update_touchscreen()
    assert len(d.device.deck.calls_named("set_touchscreen_image")) == 1


def test_button_render_count_matches_model():
    d = _daemon_with("Stream Deck XL", 32, P["Stream Deck XL"])
    d.update_all_buttons()
    assert len(d.device.deck.calls_named("set_key_image")) == 32


def test_mini_renders_six_buttons_no_crash():
    d = _daemon_with("Stream Deck Mini", 6, P["Stream Deck Mini"])
    d.update_all_buttons()      # must not raise
    assert len(d.device.deck.calls_named("set_key_image")) == 6
    assert d.device.device_connected is True


# --- targeted redraw ---------------------------------------------------------

def test_targeted_redraw_touches_only_named_button():
    d = _daemon_with("Stream Deck Plus", 8, P["Stream Deck Plus"])
    d.redraw_all({"button-2"})
    assert [args[0] for args in d.device.deck.calls_named("set_key_image")] == [1]
    assert d.device.deck.calls_named("set_touchscreen_image") == []


def test_targeted_redraw_touch_zone_sends_strip_once():
    d = _daemon_with("Stream Deck Plus", 8, P["Stream Deck Plus"])
    d.events.setup_touch_zones(d.device.device_profile)
    d.redraw_all({"touch-1", "touch-4"})
    assert d.device.deck.calls_named("set_key_image") == []
    assert len(d.device.deck.calls_named("set_touchscreen_image")) == 1


def test_render_error_does_not_flag_disconnect(monkeypatch):
    d = _daemon_with("Stream Deck Plus", 8, P["Stream Deck Plus"])

    def boom(*a, **k):
        raise ValueError("bad device image")  # message contains 'device' on purpose

    monkeypatch.setattr("streamdeckpro.daemon.rendering.render_button", boom)
    d.update_all_buttons()
    assert d.device.device_connected is True
    assert d.device.deck.calls_named("set_key_image") == []


def test_usb_write_error_flags_disconnect():
    d = _daemon_with("Stream Deck Plus", 8, P["Stream Deck Plus"])

    def boom(key, image):
        raise RuntimeError("No HID device.")

    d.device.deck.set_key_image = boom
    d.update_all_buttons()
    assert d.device.device_connected is False


# --- dead input reader -------------------------------------------------------

def test_reader_alive_without_thread_attr():
    d = _daemon_with("Stream Deck Plus", 8, P["Stream Deck Plus"])
    assert d.device.reader_alive() is True


def test_reader_alive_false_when_thread_dead():
    import threading
    d = _daemon_with("Stream Deck Plus", 8, P["Stream Deck Plus"])
    t = threading.Thread(target=lambda: None)
    t.start()
    t.join()
    d.device.deck.read_thread = t
    assert d.device.reader_alive() is False
