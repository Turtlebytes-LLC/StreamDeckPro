"""Output backends for complete macro steps. Import native APIs only on their OS."""

import os
import subprocess
import sys
from pathlib import Path


def transitions(keys):
    return [(key, True) for key in keys] + [(key, False) for key in reversed(keys)]


def linux(step):
    if not os.environ.get('WAYLAND_DISPLAY') and os.getenv('XDG_SESSION_TYPE') != 'wayland':
        return x11(step)
    from evdev import ecodes
    env = os.environ.copy()
    socket = Path(os.getenv('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')) / '.ydotool_socket'
    if socket.exists():
        env.setdefault('YDOTOOL_SOCKET', str(socket))

    def send(*args):
        subprocess.run(['ydotool', *map(str, args)], env=env, check=True, timeout=5)

    if 'keys' in step:
        aliases = {'ctrl': 'leftctrl', 'alt': 'leftalt', 'super': 'leftmeta', 'shift': 'leftshift',
                   'period': 'dot', 'return': 'enter', 'altgr': 'rightalt',
                   'bracketleft': 'leftbrace', 'bracketright': 'rightbrace', 'escape': 'esc',
                   'page_up': 'pageup', 'page_down': 'pagedown', 'iso_level3_shift': 'rightalt'}
        codes = [ecodes.ecodes['KEY_' + aliases.get(k, k).upper()] for k in step['keys']]
        send('key', *[f'{code}:{int(down)}' for code, down in transitions(codes)])
    elif 'wheel' in step:
        send('mousemove', '--wheel', '--', *step['wheel'])
    else:
        send('mousemove', '--absolute', '--', *step['at'])
        if 'button' in step:
            button = step['button']
            if 'end' in step:
                send('click', hex(0x40 + button))
                try:
                    send('mousemove', '--absolute', '--', *step['end'])
                finally:
                    send('click', hex(0x80 + button))
            else:
                send('click', hex(0xc0 + button))


def x11(step):
    def send(*args):
        subprocess.run(['xdotool', *map(str, args)], check=True, timeout=5)
    if 'keys' in step:
        names = {'backspace': 'BackSpace', 'left': 'Left', 'right': 'Right', 'up': 'Up',
                 'down': 'Down', 'tab': 'Tab', 'delete': 'Delete', 'home': 'Home', 'end': 'End',
                 'enter': 'Return', 'pageup': 'Page_Up', 'pagedown': 'Page_Down',
                 'esc': 'Escape', 'altgr': 'ISO_Level3_Shift', 'dot': 'period',
                 'leftbrace': 'bracketleft', 'rightbrace': 'bracketright', 'apostrophe': 'apostrophe'}
        keys = [names.get(k, k.upper() if k.startswith('f') and k[1:].isdigit() else k) for k in step['keys']]
        send('key', '--clearmodifiers', '+'.join(keys))
    elif 'wheel' in step:
        for amount, buttons in zip(step['wheel'], [(6, 7), (5, 4)]):
            if amount:
                send('click', '--repeat', abs(amount), buttons[int(amount > 0)])
    else:
        send('mousemove', *step['at'])
        if 'button' in step:
            button = [1, 3, 2][step['button']]
            if 'end' in step:
                send('mousedown', button)
                try:
                    send('mousemove', *step['end'])
                finally:
                    send('mouseup', button)
            else:
                send('click', button)


def windows(step):
    import ctypes
    user = ctypes.windll.user32
    if 'keys' in step:
        codes = dict(zip('backspace tab enter shift ctrl alt esc space pageup pagedown end home left up right down insert delete super'.split(),
                         [8, 9, 13, 16, 17, 18, 27, 32, 33, 34, 35, 36, 37, 38, 39, 40, 45, 46, 91]))
        codes.update({f'f{i}': 111 + i for i in range(1, 25)})
        codes.update(dict(zip('semicolon equal comma minus dot slash grave leftbrace backslash rightbrace apostrophe'.split(),
                              [186, 187, 188, 189, 190, 191, 192, 219, 220, 221, 222])))
        keys = [ord(k.upper()) if len(k) == 1 else codes[k] for k in step['keys']]
        for code, down in transitions(keys):
            user.keybd_event(code, 0, (0 if down else 2) | int(33 <= code <= 46), 0)
    elif 'wheel' in step:
        for delta, flag in zip(step['wheel'], [0x1000, 0x800]):
            if delta:
                user.mouse_event(flag, 0, 0, delta * 120, 0)
    else:
        user.SetCursorPos(*step['at'])
        if 'button' in step:
            flag = [2, 8, 32][step['button']]
            user.mouse_event(flag, 0, 0, 0, 0)
            if 'end' in step:
                user.SetCursorPos(*step['end'])
            user.mouse_event(flag * 2, 0, 0, 0, 0)


def macos(step):
    import ctypes as c
    cg = c.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
    cf = c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')

    class Point(c.Structure):
        _fields_ = [('x', c.c_double), ('y', c.c_double)]

    def post(create, *args):
        create.restype = c.c_void_p
        event = create(None, *args)
        if not event:
            raise OSError('Cannot create macOS input event')
        cg.CGEventPost(0, c.c_void_p(event))
        cf.CFRelease(c.c_void_p(event))

    if 'keys' in step:
        codes = dict(zip('asdfhgzxcv', range(10)))
        codes.update(dict(zip('bqweryt123465', range(11, 24))))
        codes.update(dict(zip('equal 9 7 minus 8 0 rightbrace o u leftbrace i p enter l j apostrophe k semicolon backslash comma slash n m dot tab space grave backspace'.split(), range(24, 52))))
        codes.update(esc=53, super=55, shift=56, alt=58, ctrl=59, home=115, pageup=116,
                     delete=117, end=119, pagedown=121, left=123, right=124, down=125, up=126)
        codes.update(dict(zip([f'f{i}' for i in range(1, 13)], [122,120,99,118,96,97,98,100,101,109,103,111])))
        for code, down in transitions([codes[k] for k in step['keys']]):
            post(cg.CGEventCreateKeyboardEvent, code, down)
    elif 'wheel' in step:
        x, y = step['wheel']
        cg.CGEventCreateScrollWheelEvent.argtypes = [c.c_void_p, c.c_uint32, c.c_uint32]
        post(cg.CGEventCreateScrollWheelEvent, 1, 2, y, x)
    else:
        mouse = cg.CGEventCreateMouseEvent
        if 'button' not in step:
            post(mouse, 5, Point(*step['at']), 0)
            return
        button = step['button']
        down, drag = [(1, 6), (3, 7), (25, 27)][button]
        post(mouse, down, Point(*step['at']), button)
        if 'end' in step:
            post(mouse, drag, Point(*step['end']), button)
        post(mouse, down + 1, Point(*step.get('end', step['at'])), button)


def emit(step):
    {'win32': windows, 'darwin': macos, 'linux': linux}[sys.platform](step)
