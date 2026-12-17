"""Dial macro transport. Each detent consumes a whole chord or mouse gesture."""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .macro_output import emit

OPPOSITE = {'left': 'right', 'right': 'left', 'up': 'down', 'down': 'up'}
PRINTABLE = set('abcdefghijklmnopqrstuvwxyz0123456789') | set(
    'space equal minus dot comma slash backslash leftbrace rightbrace apostrophe grave semicolon'.split())


def inverse(step):
    if 'wheel' in step:
        return {'wheel': [-n for n in step['wheel']]}
    keys = step.get('keys', [])
    if len(keys) == 1 and keys[0] in OPPOSITE:
        return {'keys': [OPPOSITE[keys[0]]]}
    if keys and keys[-1] in PRINTABLE and keys[:-1] in ([], ['shift']):
        return {'keys': ['backspace']}
    return None


def load_steps(root):
    file = root / 'steps.json'
    if file.exists():
        return json.loads(file.read_text())
    legacy = root / 'macro.txt'
    if not legacy.exists():
        return []
    return [{'keys': line.lower().split('+')} for line in legacy.read_text().splitlines() if line.strip()]


def play(root, action, send=emit):
    steps = load_steps(root)
    total = len(steps)
    cursor = root / 'cursor'
    try:
        i = max(0, min(total, int(cursor.read_text())))
    except (FileNotFoundError, ValueError):
        i = 0
    if not total:
        return 'Press to record a macro'
    if action == 'press':
        cursor.write_text('0')
        for index, step in enumerate(steps, 1):
            send(step)
            cursor.write_text(str(index))
            time.sleep(0.05)
        return f'Played {total} steps'
    if action == 'cw':
        if i == total:
            return 'End of macro. Press for full playback'
        send(steps[i])
        i += 1
        message = 'Played'
    elif action == 'ccw':
        if not i:
            return 'Start of macro'
        undo = inverse(steps[i - 1])
        if undo:
            send(undo)
        i -= 1
        message = 'Reversed' if undo else 'Rewound only'
    else:
        raise ValueError('Unknown dial action')
    cursor.write_text(str(i))
    return f'{message} · {i}/{total}'


def notify(message):
    if shutil.which('notify-send'):
        subprocess.run(['notify-send', '-t', '1500', '-h', 'string:x-canonical-private-synchronous:sdp-macro',
                        'Dial macro', message], check=False)
    else:
        print(message, flush=True)


def run(root, action):
    from PyQt6.QtCore import QLockFile
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = QLockFile(str(root / 'transport.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(1200):
        return 'Macro busy'
    recording = QLockFile(str(root / 'recording.lock'))
    recording.setStaleLockTime(0)
    if not recording.tryLock():
        if action in ('press', 'clear'):
            (root / 'finish').write_text('save' if action == 'press' else 'cancel')
            return 'Stopping recording'
        return 'Recording · press to finish'
    if action == 'clear':
        for name in ['steps.json', 'macro.txt', 'cursor']:
            (root / name).unlink(missing_ok=True)
        return 'Cleared · press to record'
    if action == 'press' and not load_steps(root):
        from .macro_pad import record
        finish = root / 'finish'
        finish.unlink(missing_ok=True)
        lock.unlock()
        try:
            steps = record(finish)
        finally:
            finish.unlink(missing_ok=True)
        if not steps:
            return 'Recording cancelled'
        tmp = root / 'steps.tmp'
        tmp.write_text(json.dumps(steps))
        tmp.replace(root / 'steps.json')
        (root / 'cursor').write_text('0')
        return f'Saved {len(steps)} steps'
    if action in ('cw', 'ccw'):
        # Coalesce a duplicate same-direction TURN, never a quick reversal.
        stamp = root / 'last-turn'
        now = time.monotonic_ns()
        if stamp.exists():
            previous, _, when = stamp.read_text().partition(' ')
            if previous == action and when.isdigit() and 0 <= now - int(when) < 35_000_000:
                return None
        stamp.write_text(f'{action} {now}')
    return play(root, action)


if __name__ == '__main__':
    os.umask(0o077)
    state = Path(os.getenv('XDG_STATE_HOME', Path.home() / '.local/state')) / 'streamdeckpro'
    try:
        slot = int(sys.argv[2]) if len(sys.argv) > 2 else 1
        folder = 'macro-dial' if slot == 1 else f'macro-dial-{slot}'
        message = run(state / folder, sys.argv[1])
        if message:
            notify(message)
    except (OSError, ImportError, KeyError, ValueError, subprocess.SubprocessError) as exc:
        notify(f'Macro stopped: {exc}')
        sys.exit(1)
