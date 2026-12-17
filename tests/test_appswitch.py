"""App-aware profile switching: mapping parse and switch decisions."""

from streamdeckpro import appswitch


def test_load_mapping_parses_and_ignores_noise(tmp_path):
    conf = tmp_path / "app-profiles.conf"
    conf.write_text(
        "# comment\n"
        "\n"
        "firefox = web\n"
        "code=dev\n"
        "  Slack  =  chat  \n"
        "garbage-no-equals\n"
    )
    assert appswitch.load_mapping(str(conf)) == {
        "firefox": "web",
        "code": "dev",
        "Slack": "chat",
    }


def test_load_mapping_missing_file(tmp_path):
    assert appswitch.load_mapping(str(tmp_path / "nope.conf")) == {}


def test_resolve_profile_exact_and_case_insensitive():
    mapping = {"firefox": "web", "Code": "dev"}
    assert appswitch.resolve_profile("firefox", mapping) == "web"
    assert appswitch.resolve_profile("code", mapping) == "dev"   # case-insensitive
    assert appswitch.resolve_profile("unknown", mapping) is None
    assert appswitch.resolve_profile(None, mapping) is None


def test_decide_switch_only_on_change():
    mapping = {"firefox": "web"}
    assert appswitch.decide_switch("firefox", mapping, "default") == "web"
    assert appswitch.decide_switch("firefox", mapping, "web") is None   # already there
    assert appswitch.decide_switch("terminal", mapping, "default") is None  # unmapped


def test_detect_window_class_hyprland(monkeypatch):
    def fake_run(argv):
        if argv[0] == "hyprctl":
            return "Window abc -> title\n\tclass: firefox\n\tat: 0,0"
        return None
    monkeypatch.setattr(appswitch, "_run", fake_run)
    assert appswitch.detect_window_class() == "firefox"


def test_detect_window_class_x11_fallback(monkeypatch):
    def fake_run(argv):
        if argv[0] == "xdotool":
            return "Code"
        return None  # hyprctl unavailable
    monkeypatch.setattr(appswitch, "_run", fake_run)
    assert appswitch.detect_window_class() == "Code"


def test_detect_window_class_none(monkeypatch):
    monkeypatch.setattr(appswitch, "_run", lambda argv: None)
    assert appswitch.detect_window_class() is None


def test_manual_switch_sticks_until_focus_changes(monkeypatch):
    windows = iter(['Konsole', 'Konsole', 'other', 'Konsole'])
    monkeypatch.setattr(appswitch, 'detect_window_class', lambda: next(windows))
    focus = appswitch.FocusTracker()
    rules = {'konsole': 'term'}
    assert focus.poll(rules, 'default') == 'term'
    assert focus.poll(rules, 'dev') is None
    assert focus.poll(rules, 'dev') is None
    assert focus.poll(rules, 'dev') == 'term'


def test_xprop_class(monkeypatch):
    monkeypatch.delenv('WAYLAND_DISPLAY', raising=False)
    def fake_run(argv):
        if argv[0] == 'xprop':
            return 'window id # 0x1' if '-root' in argv else 'WM_CLASS(STRING) = "idea", "jetbrains-idea"'
    monkeypatch.setattr(appswitch, '_run', fake_run)
    assert appswitch.detect_window_class() == 'jetbrains-idea'


def test_plasma_wayland_class(monkeypatch):
    monkeypatch.setenv('WAYLAND_DISPLAY', 'wayland-0')
    monkeypatch.setenv('XDG_CURRENT_DESKTOP', 'KDE')
    monkeypatch.setattr(appswitch, '_run', lambda args: 'konsole' if args[0] == 'kdotool' else None)
    assert appswitch.detect_window_class() == 'konsole'


def test_unmapped_app_restores_original_page_after_chain(monkeypatch):
    windows = iter(['Konsole', 'idea', None, 'browser'])
    monkeypatch.setattr(appswitch, 'detect_window_class', lambda: next(windows))
    tracker = appswitch.FocusTracker()
    rules = {'konsole': 'term', 'idea': 'dev'}
    assert tracker.poll(rules, 'music') == 'term'
    assert tracker.poll(rules, 'term') == 'dev'
    assert tracker.poll(rules, 'dev') is None
    assert tracker.poll(rules, 'dev') == 'music'


def test_manual_selection_on_exit_wins(monkeypatch):
    windows = iter(['Konsole', 'browser'])
    monkeypatch.setattr(appswitch, 'detect_window_class', lambda: next(windows))
    tracker = appswitch.FocusTracker()
    rules = {'konsole': 'term'}
    assert tracker.poll(rules, 'music') == 'term'
    assert tracker.poll(rules, 'gaming') is None
