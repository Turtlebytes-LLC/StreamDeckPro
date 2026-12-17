"""Characterization of event routing: which script fires for which gesture."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from streamdeckpro.events import EventDispatcher
from conftest import event

PLUS_PROFILE = {
    "buttons": 8,
    "button_layout": (4, 2),
    "button_size": (120, 120),
    "dials": 4,
    "touchscreen": {"width": 800, "height": 100, "zones": 4},
    "pedals": 0,
}


@pytest.fixture
def dispatcher():
    ran = []
    cfg = SimpleNamespace(
        BUTTONS_DIR=Path("/x/buttons"),
        DIALS_DIR=Path("/x/dials"),
        TOUCH_DIR=Path("/x/touchscreen"),
    )
    d = EventDispatcher(cfg, lambda script, desc: ran.append(script.name))
    d.setup_touch_zones(PLUS_PROFILE)
    d.ran = ran
    return d


# --- buttons -----------------------------------------------------------------

def test_short_press_runs_button_script(dispatcher):
    dispatcher.button_callback(None, 0, True)
    dispatcher.button_callback(None, 0, False)
    assert "button-1.sh" in dispatcher.ran
    assert "button-1-longpress.sh" not in dispatcher.ran


def test_longpress_suppresses_short_release(dispatcher):
    dispatcher.button_callback(None, 2, True)
    dispatcher.trigger_button_longpress(2, 3)
    dispatcher.button_callback(None, 2, False)
    assert "button-3-longpress.sh" in dispatcher.ran
    assert "button-3.sh" not in dispatcher.ran


# --- dials -------------------------------------------------------------------

def test_dial_turn_cw_ccw(dispatcher):
    dispatcher.dial_callback(None, 0, event("TURN"), 1)
    dispatcher.dial_callback(None, 0, event("TURN"), -1)
    assert "dial-1-cw.sh" in dispatcher.ran
    assert "dial-1-ccw.sh" in dispatcher.ran


def test_dial_short_press(dispatcher):
    dispatcher.dial_callback(None, 1, event("PUSH"), True)
    dispatcher.dial_callback(None, 1, event("PUSH"), False)
    assert "dial-2-press.sh" in dispatcher.ran
    assert "dial-2-longpress.sh" not in dispatcher.ran


def test_dial_longpress_suppresses_press(dispatcher):
    dispatcher.dial_callback(None, 0, event("PUSH"), True)
    dispatcher.trigger_dial_longpress(0, 1)
    dispatcher.dial_callback(None, 0, event("PUSH"), False)
    assert "dial-1-longpress.sh" in dispatcher.ran
    assert "dial-1-press.sh" not in dispatcher.ran


# --- touchscreen tap vs swipe ------------------------------------------------

def test_tap_runs_zone_script(dispatcher):
    dispatcher.touchscreen_callback(None, event("SHORT"), {"x": 100})
    assert "touch-1.sh" in dispatcher.ran


def test_small_movement_is_tap_not_swipe(dispatcher):
    dispatcher.swipe_in_progress = True
    dispatcher.swipe_start_x = 100
    dispatcher.swipe_start_y = 50
    dispatcher.swipe_end_x = 110   # dx = 10 < 30
    dispatcher.swipe_end_y = 55    # dy = 5  < 30
    dispatcher.touchscreen_callback(None, event("SHORT"), {"x": 100})
    assert "touch-1.sh" in dispatcher.ran
    assert not any("swipe" in n for n in dispatcher.ran)


# --- swipe direction (|dx| vs |dy|) ------------------------------------------

def test_swipe_direction_horizontal(dispatcher):
    dispatcher.swipe_start_x = 100
    dispatcher._execute_swipe(dx=100, dy=0)
    dispatcher._execute_swipe(dx=-100, dy=0)
    assert "touch-1-swipe-right.sh" in dispatcher.ran
    assert "touch-1-swipe-left.sh" in dispatcher.ran


def test_swipe_direction_vertical(dispatcher):
    dispatcher.swipe_start_x = 100
    dispatcher._execute_swipe(dx=0, dy=100)
    dispatcher._execute_swipe(dx=0, dy=-100)
    assert "touch-1-swipe-down.sh" in dispatcher.ran
    assert "touch-1-swipe-up.sh" in dispatcher.ran


# --- full-strip swipes and local gestures ---------------------------

def test_longswipe_right_from_left_edge(dispatcher):
    dispatcher.swipe_start_x = 145
    dispatcher._execute_swipe(dx=500, dy=0)
    assert "longswipe-right.sh" in dispatcher.ran


def test_longswipe_left_from_right_edge(dispatcher):
    dispatcher.swipe_start_x = 645
    dispatcher._execute_swipe(dx=-500, dy=0)
    assert "longswipe-left.sh" in dispatcher.ran


def test_edge_swipe_below_threshold_is_normal_swipe(dispatcher):
    dispatcher.swipe_start_x = 145
    dispatcher._execute_swipe(dx=100, dy=0)
    assert "longswipe-right.sh" not in dispatcher.ran
    assert "touch-1-swipe-right.sh" in dispatcher.ran


def test_return_to_origin_does_not_swipe(dispatcher):
    for x, end in [(680, 580), (580, 680)]:
        dispatcher.touchscreen_callback(None, event('DRAG'), dict(x=x, y=50, x_out=end, y_out=50))
    dispatcher.swipe_completion_timer.cancel()
    dispatcher._complete_swipe()
    assert not dispatcher.ran


def test_diagonal_at_edge_is_not_a_shortcut(dispatcher):
    dispatcher.swipe_start_x = 780
    dispatcher._execute_swipe(-70, 68)
    assert not dispatcher.ran


def test_small_drag_cannot_trigger_a_hold(dispatcher):
    dispatcher.touchscreen_callback(None, 'DRAG', dict(x=650, y=30, x_out=655, y_out=31))
    dispatcher.swipe_completion_timer.cancel()
    dispatcher._complete_swipe()
    assert not dispatcher.ran


def test_short_drag_outside_edge_band_stays_local(dispatcher):
    dispatcher.swipe_start_x = 81
    dispatcher._execute_swipe(110, 5)
    assert dispatcher.ran == ['touch-1-swipe-right.sh']


def test_middle_to_edge_stays_local(dispatcher):
    dispatcher.swipe_start_x = 270
    dispatcher._execute_swipe(480, 5)
    assert dispatcher.ran == ['touch-2-swipe-right.sh']


def test_vertical_swipe_at_outer_edge_is_local(dispatcher):
    dispatcher.swipe_start_x = 790
    dispatcher._execute_swipe(-52, -80)
    assert dispatcher.ran == ['touch-4-swipe-up.sh']


def test_long_swipe_navigates_without_running_script(dispatcher):
    directions = []
    dispatcher.config.navigate = lambda direction: directions.append(direction) or True
    dispatcher.touchscreen_callback(None, event('DRAG'), dict(x=90, y=40, x_out=690, y_out=42))
    dispatcher.touchscreen_callback(None, event('SHORT'), {'x': 690})
    assert directions == ['right']
    assert not dispatcher.ran


@pytest.mark.parametrize('start,end,direction', [(730, 470, 'left'), (75, 325, 'right')])
def test_inward_swipe_from_outer_zone(dispatcher, start, end, direction):
    dispatcher.touchscreen_callback(None, 'DRAG', dict(x=start, y=60, x_out=end, y_out=40))
    dispatcher.swipe_completion_timer.cancel()
    dispatcher._complete_swipe()
    assert dispatcher.ran == [f'longswipe-{direction}.sh']


@pytest.mark.parametrize('start,end', [(694, 603), (657, 580), (735, 654), (795, 685), (769, 663), (29, 123), (10, 102), (50, 130)])
def test_plus_edge_reports_switch_pages_without_running_local_actions(dispatcher, tmp_path, start, end):
    from streamdeckpro.profiles import ProfileManager

    profiles = tmp_path / 'profiles'
    (profiles / 'Konsole').mkdir(parents=True)
    active = tmp_path / '.profile'
    active.write_text('Konsole')
    dispatcher.config = ProfileManager(SimpleNamespace(
        SDP_HOME=tmp_path, PROFILE_FILE=active, PROFILES_DIR=profiles))
    dispatcher.touchscreen_callback(None, 'DRAG', dict(x=start, y=50, x_out=end, y_out=45))
    dispatcher.swipe_completion_timer.cancel()
    dispatcher._complete_swipe()
    assert active.read_text() == 'default'
    assert not dispatcher.ran


@pytest.mark.parametrize('x,expected', [(300, ['touch-2-swipe-down.sh']), (700, [])])
def test_short_vertical_media_swipe_does_not_lower_power_threshold(dispatcher, x, expected, tmp_path):
    dispatcher.config.TOUCH_DIR = tmp_path
    (tmp_path / 'touch-2-swipe-down.sh').write_text('exec bash "$SDP_HOME/lib/sdp-media.sh" play-pause')
    (tmp_path / 'touch-4-swipe-down.sh').write_text('shutdown -h now')
    dispatcher.touchscreen_callback(None, 'DRAG', dict(x=x, y=34, x_out=x+4, y_out=76))
    dispatcher.swipe_completion_timer.cancel()
    dispatcher._complete_swipe()
    assert dispatcher.ran == expected
