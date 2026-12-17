from types import SimpleNamespace

import pytest

from streamdeckpro.page_controls import change, describe


@pytest.fixture
def pages(tmp_path):
    cfg = SimpleNamespace(SDP_HOME=tmp_path, PROFILES_DIR=tmp_path / 'profiles')
    for root in [tmp_path, cfg.PROFILES_DIR / 'work', cfg.PROFILES_DIR / 'other']:
        for group in ('buttons', 'touchscreen', 'dials'):
            (root / group).mkdir(parents=True)
    return cfg


def test_copy_one_key_and_backup(pages):
    src = pages.SDP_HOME / 'buttons'
    dest = pages.PROFILES_DIR / 'work/buttons'
    (src / 'button-1-longpress.sh').write_text('press')
    (src / 'button-1.txt').write_text('Files')
    (src / 'button-10.txt').write_text('ten')
    (dest / 'button-1.svg').write_text('old')
    (dest / 'button-2.txt').write_text('two')
    result = change(pages, 'work', 'buttons', 'copy', 'default', 1)
    assert (dest / 'button-1-longpress.sh').read_text() == 'press'
    assert (dest / 'button-1.txt').read_text() == 'Files'
    assert not (dest / 'button-10.txt').exists()
    assert not (dest / 'button-1.svg').exists()
    assert (dest / 'button-2.txt').read_text() == 'two'
    assert (result['backup'] / 'button-1.svg').read_text() == 'old'
    (src / 'button-1.txt').write_text('changed')
    assert (dest / 'button-1.txt').read_text() == 'Files'


def test_copy_touch_group(pages):
    src = pages.SDP_HOME / 'touchscreen'
    for file in ['touch-1.png', 'touch-2-swipe-up.sh', 'longswipe-left.sh', 'touch-3-position.txt']:
        (src / file).write_text('sample')
    change(pages, 'work', 'touchscreen', 'copy', 'default')
    assert {p.name for p in (pages.PROFILES_DIR / 'work/touchscreen').iterdir()} == {p.name for p in src.iterdir()}


def test_links_and_cycle_protection(pages):
    change(pages, 'work', 'dials', 'link', 'other')
    assert describe(pages, 'work')['links'] == {'dials': 'other'}
    with pytest.raises(ValueError):
        change(pages, 'other', 'dials', 'link', 'work')
    with pytest.raises(ValueError):
        change(pages, 'work', 'dials', 'copy', 'default')
    change(pages, 'work', 'dials', 'unlink')
    assert not describe(pages, 'work')['links']


@pytest.mark.parametrize('name', ['.', '..', '../buttons', '/tmp', 'missing'])
def test_invalid_page(pages, name):
    with pytest.raises(ValueError):
        change(pages, name, 'buttons', 'link', 'default')
