"""No real keyboard or mouse input during tests."""
import pytest
from streamdeckpro import macro


@pytest.mark.parametrize('keys,expected', [
    (['a'], ['backspace']), (['shift', 'b'], ['backspace']),
    (['left'], ['right']), (['down'], ['up']), (['ctrl', 's'], None),
    (['enter'], None), (['f1'], None), (['backspace'], None),
])
def test_reverse_key(keys, expected):
    assert macro.inverse({'keys': keys}) == ({'keys': expected} if expected else None)


def test_scroll_reverses_without_repeating_click():
    assert macro.inverse({'wheel': [0, -2]}) == {'wheel': [0, 2]}
    assert macro.inverse({'button': 0, 'at': [10, 10]}) is None


def test_legacy_steps_and_cursor(tmp_path):
    (tmp_path / 'macro.txt').write_text('ctrl+F1\na\n')
    sent = []
    for action in ['cw', 'cw', 'ccw', 'ccw', 'cw']:
        macro.play(tmp_path, action, sent.append)
    assert sent == [{'keys': keys} for keys in [['ctrl', 'f1'], ['a'], ['backspace'], ['ctrl', 'f1']]]


def test_failed_step_is_retryable(tmp_path):
    (tmp_path / 'macro.txt').write_text('F1\n')
    with pytest.raises(OSError):
        macro.play(tmp_path, 'cw', lambda step: (_ for _ in ()).throw(OSError()))
    sent = []
    macro.play(tmp_path, 'cw', sent.append)
    assert sent == [{'keys': ['f1']}]


def test_full_play_and_reverse(tmp_path, monkeypatch):
    monkeypatch.setattr(macro.time, 'sleep', lambda _: None)
    (tmp_path / 'steps.json').write_text('[{"keys":["f1"]},{"wheel":[0,-2]}]')
    sent = []
    macro.play(tmp_path, 'press', sent.append)
    macro.play(tmp_path, 'ccw', sent.append)
    assert sent == [{'keys': ['f1']}, {'wheel': [0, -2]}, {'wheel': [0, 2]}]


def test_wayland_chord_releases_in_reverse_order(monkeypatch):
    from streamdeckpro import macro_output
    pytest.importorskip('evdev')
    commands = []
    monkeypatch.setenv('WAYLAND_DISPLAY', 'wayland-0')
    monkeypatch.setattr(macro_output.subprocess, 'run', lambda args, **kw: commands.append(args))
    macro_output.linux({'keys': ['ctrl', 'shift', 'f1']})
    assert commands == [['ydotool', 'key', '29:1', '42:1', '59:1', '59:0', '42:0', '29:0']]


def test_x11_scroll(monkeypatch):
    from streamdeckpro import macro_output
    commands = []
    monkeypatch.setattr(macro_output.subprocess, 'run', lambda args, **kw: commands.append(args))
    macro_output.x11({'wheel': [0, -2]})
    assert commands == [['xdotool', 'click', '--repeat', '2', '5']]


def test_windows_chord(monkeypatch):
    import ctypes
    from unittest.mock import Mock
    from streamdeckpro import macro_output
    native = Mock()
    monkeypatch.setattr(ctypes, 'windll', native, raising=False)
    macro_output.windows({'keys': ['ctrl', 'f1']})
    assert [(call.args[0], call.args[2]) for call in native.user32.keybd_event.call_args_list] == [
        (17, 0), (112, 0), (112, 2), (17, 2)]


def test_macos_chord(monkeypatch):
    import ctypes
    from unittest.mock import Mock
    from streamdeckpro import macro_output
    core = Mock()
    core.CGEventCreateKeyboardEvent.return_value = 1
    monkeypatch.setattr(ctypes, 'CDLL', lambda path: core)
    macro_output.macos({'keys': ['super', 't']})
    assert [call.args[1:] for call in core.CGEventCreateKeyboardEvent.call_args_list] == [
        (55, True), (17, True), (17, False), (55, False)]


def test_recording_pad_groups_function_keys_and_mouse(tmp_path, monkeypatch):
    pytest.importorskip('PyQt6')
    monkeypatch.setenv('QT_QPA_PLATFORM', 'offscreen')
    from PyQt6.QtTest import QTest
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication
    from streamdeckpro.macro_pad import Pad

    app = QApplication.instance() or QApplication([])
    pad = Pad()
    pad.show()
    QTest.keyClick(pad, Qt.Key.Key_F1, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
    QTest.keyClick(pad, Qt.Key.Key_Tab)
    QTest.mouseClick(pad, Qt.MouseButton.LeftButton)
    assert pad.steps[:2] == [{'keys': ['ctrl', 'shift', 'f1']}, {'keys': ['tab']}]
    assert pad.steps[2]['button'] == 0
    QTest.keyClick(pad, Qt.Key.Key_Escape, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
    assert not pad.isVisible()
    app.processEvents()
