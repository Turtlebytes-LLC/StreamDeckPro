"""Run the shared media helper against a simulated playerctl only."""

import os
from pathlib import Path
import subprocess

import pytest


@pytest.mark.parametrize('players,expected', [
    ('kdeconnect.mpris_1 Paused\nspotify Paused', 'spotify'),
    ('spotify Paused\nfirefox.instance1 Playing', 'firefox.instance1'),
    ('kdeconnect.mpris_1 Playing\nspotify Paused', 'spotify'),
    ('chromium.instance3 Paused', 'chromium.instance3'),
    ('kdeconnect.mpris_1 Playing', None),
    ('', None),
])
def test_media_target(tmp_path, players, expected):
    fake = tmp_path / 'playerctl'
    fake.write_text("""#!/bin/bash
case "$1" in
    --list-all) while read -r name state; do echo "$name"; done <<< "$PLAYERS";;
    --player)
      if [[ "$3" == status ]]; then
        while read -r name state; do [[ "$name" == "$2" ]] && echo "$state"; done <<< "$PLAYERS"
      else
        echo "$2 $3" >> "$OUTPUT"
      fi;;
esac
exit 0
""")
    fake.chmod(0o755)
    output = tmp_path / 'sent'
    helper = Path(__file__).resolve().parents[1] / 'lib/sdp-media.sh'
    res = subprocess.run(['/bin/bash', str(helper), 'play-pause'],
                         env=dict(os.environ, PATH=str(tmp_path), PLAYERS=players, OUTPUT=str(output)))
    if expected:
        assert res.returncode == 0
        assert output.read_text() == f'{expected} play-pause\n'
    else:
        assert res.returncode != 0
        assert not output.exists()
