"""Profile-aware path resolution and switching."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from streamdeckpro.profiles import ProfileManager


def make_config(tmp_path):
    """A config stand-in rooted at tmp_path, mirroring the real module layout."""
    return SimpleNamespace(
        SDP_HOME=tmp_path,
        BUTTONS_DIR=tmp_path / "buttons",
        DIALS_DIR=tmp_path / "dials",
        TOUCH_DIR=tmp_path / "touchscreen",
        PROFILES_DIR=tmp_path / "profiles",
        PROFILE_FILE=tmp_path / ".profile",
        BRIGHTNESS_FILE=tmp_path / ".brightness",
    )


@pytest.fixture
def pm(tmp_path):
    return ProfileManager(make_config(tmp_path))


# --- default fallback --------------------------------------------------------

def test_no_profile_file_is_default(pm, tmp_path):
    assert pm.active_profile_name() == "default"
    assert pm.BUTTONS_DIR == tmp_path / "buttons"
    assert pm.DIALS_DIR == tmp_path / "dials"
    assert pm.TOUCH_DIR == tmp_path / "touchscreen"


def test_empty_profile_file_is_default(pm, tmp_path):
    (tmp_path / ".profile").write_text("  \n")
    assert pm.active_profile_name() == "default"
    assert pm.BUTTONS_DIR == tmp_path / "buttons"


def test_literal_default_maps_to_toplevel(pm, tmp_path):
    (tmp_path / ".profile").write_text("default")
    assert pm.BUTTONS_DIR == tmp_path / "buttons"


# --- named profiles ----------------------------------------------------------

def test_named_profile_resolves_under_profiles_dir(pm, tmp_path):
    (tmp_path / "profiles" / "work" / "buttons").mkdir(parents=True)
    (tmp_path / ".profile").write_text("work\n")
    assert pm.active_profile_name() == "work"
    assert pm.BUTTONS_DIR == tmp_path / "profiles" / "work" / "buttons"
    assert pm.TOUCH_DIR == tmp_path / "profiles" / "work" / "touchscreen"


def test_missing_profile_dir_falls_back_to_default(pm, tmp_path):
    (tmp_path / ".profile").write_text("ghost")
    # 'ghost' named but no profiles/ghost dir -> safe fallback to top-level
    assert pm.BUTTONS_DIR == tmp_path / "buttons"


# --- listing -----------------------------------------------------------------

def test_list_profiles_default_first(pm, tmp_path):
    (tmp_path / "profiles" / "work").mkdir(parents=True)
    (tmp_path / "profiles" / "gaming").mkdir(parents=True)
    assert pm.list_profiles() == ["default", "gaming", "work"]


def test_list_profiles_no_dir(pm):
    assert pm.list_profiles() == ["default"]


# --- config delegation -------------------------------------------------------

def test_delegates_unknown_attrs_to_config(pm, tmp_path):
    # Not a path property - must pass through to the wrapped config.
    assert pm.BRIGHTNESS_FILE == tmp_path / ".brightness"
    assert pm.SDP_HOME == tmp_path


def test_switch_reflects_immediately(pm, tmp_path):
    (tmp_path / "profiles" / "gaming" / "dials").mkdir(parents=True)
    assert pm.BUTTONS_DIR == tmp_path / "buttons"
    (tmp_path / ".profile").write_text("gaming")
    assert pm.DIALS_DIR == tmp_path / "profiles" / "gaming" / "dials"


def test_navigation_follows_saved_order_and_wraps(pm, tmp_path):
    for page in ['term', 'dev']:
        (tmp_path / 'profiles' / page).mkdir(parents=True)
    (tmp_path / '.deck-pages.json').write_text(
        '{"order":["term","gone","default","dev"],"right":"next","left":"previous"}')
    assert pm.navigate('right')
    assert pm.active_profile_name() == 'dev'
    assert pm.navigate('right')
    assert pm.active_profile_name() == 'term'
    assert pm.navigate('left')
    assert pm.active_profile_name() == 'dev'


def test_explicit_script_mode(pm, tmp_path):
    (tmp_path / ".deck-pages.json").write_text('{"right":"script"}')
    assert not pm.navigate('right')


def test_navigation_defaults(pm, tmp_path):
    for name in ['a', 'b']:
        (tmp_path / 'profiles' / name).mkdir(parents=True)
    assert pm.navigate('left')
    assert pm.active_profile_name() == 'b'
    assert pm.navigate('right')
    assert pm.active_profile_name() == 'default'


def test_group_link_is_live_and_unlock_restores_page(pm, tmp_path):
    page = tmp_path / 'profiles' / 'work'
    (page / 'touchscreen').mkdir(parents=True)
    (tmp_path / 'touchscreen').mkdir()
    (page / 'touchscreen/touch-2.sh').write_text('private')
    (tmp_path / '.profile').write_text('work')
    marker = page / '.link-touchscreen'
    marker.write_text('default')
    assert pm.TOUCH_DIR == tmp_path / 'touchscreen'
    assert pm.BUTTONS_DIR == page / 'buttons'
    assert pm.DIALS_DIR == page / 'dials'
    marker.unlink()
    assert (pm.TOUCH_DIR / 'touch-2.sh').read_text() == 'private'


def test_group_link_follows_named_sources_and_ignores_cycles(pm, tmp_path):
    for name in ['work', 'music']:
        (tmp_path / 'profiles' / name / 'dials').mkdir(parents=True)
    (tmp_path / '.profile').write_text('work')
    (tmp_path / 'profiles/work/.link-dials').write_text('music')
    assert pm.DIALS_DIR == tmp_path / 'profiles/music/dials'
    (tmp_path / 'profiles/music/.link-dials').write_text('work')
    assert pm.DIALS_DIR == tmp_path / 'profiles/work/dials'
    (tmp_path / 'profiles/work/.link-dials').write_text('../')
    assert pm.DIALS_DIR == tmp_path / 'profiles/work/dials'
