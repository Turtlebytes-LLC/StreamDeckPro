"""Opt-in deck panorama, short-lived notifications and read-only key badges."""
import html
import ipaddress
import socket
import json
import math
import os
import random
import re
import subprocess
import sys
import threading
from pathlib import Path
from http.client import HTTPConnection, HTTPSConnection
from urllib.parse import urlsplit

from PIL import Image, ImageDraw, ImageFilter, ImageOps
from .badge_auth import BadgeError, token_for
from .widgets import _font, FONT_BOLD


def scene(style, size, phase):
    w, h = size
    sky = Image.new('RGB', size, '#080d26')
    draw = ImageDraw.Draw(sky)
    rng = random.Random(5)
    for _ in range(w // 2):
        x, y = rng.randrange(w), rng.randrange(h)
        draw.point((x, y), fill=rng.choice(['#40537c', '#b2d8fd', '#8a78bd']))
    colors = ('#5531ee', '#ea396f', '#ffb139') if style == 'sunset' else ('#ac39ff', '#235eff', '#18edc6')
    light = Image.new('RGB', size)
    pen = ImageDraw.Draw(light)
    for i, color in enumerate(colors):
        for j in range(14):
            points = [(x, h * (.35 + .15*i + .009*j + .23*math.sin(6*x/w+phase+i*.9+j*.04)
                                + .095*math.cos(10*x/w-phase+i))) for x in range(0, w+4, 4)]
            pen.line(points, fill=color, width=max(2, h//65))
            if j % 4 == 0:
                draw.line(points, fill=color, width=1)
    from PIL import ImageChops
    return ImageChops.screen(sky, light.filter(ImageFilter.GaussianBlur(max(3, h//22))))


def preview(fields):
    if not isinstance(fields, list) or len(fields) < 5:
        return ''
    text = ' · '.join(str(s) for s in (fields[3] or fields[0], fields[4]) if s)
    return ' '.join(html.unescape(re.sub('<[^>]*>', '', text)).split())[:100]


def read_object(path):
    try:
        data = json.loads(path.read_text(encoding='utf8'))
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {}


URL_FILE = Path.home() / '.streamdeckpro-urls.json'


def service_urls():
    saved = read_object(URL_FILE)
    return {
        'ha': saved.get('ha') or os.getenv('SDP_HA_URL', ''),
        'todizzle': saved.get('todizzle') or 'https://todizzle.life',
    }


def fetch(base, path, token, *, home_assistant=False):
    if (not base.hostname or base.username is not None or base.port == 0
            or base.path not in ('', '/') or base.query or base.fragment):
        raise ValueError('Invalid server origin')
    headers = {'Authorization': 'Bearer ' + token, 'Accept': 'application/json'}
    if base.scheme == 'https':
        conn = HTTPSConnection(base.hostname, base.port, timeout=4)
    elif home_assistant and base.scheme == 'http':
        # Pin the checked address so DNS cannot change between lookup and connect.
        address = ipaddress.IPv4Address(socket.gethostbyname(base.hostname))
        if not any(address in ipaddress.ip_network(net) for net in
                   ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '127.0.0.0/8')):
            raise ValueError('HTTP requires a private network')
        headers['Host'] = base.netloc
        conn = HTTPConnection(str(address), base.port, timeout=4)
    else:
        raise ValueError('HTTPS required')
    try:
        conn.request('GET', path, headers=headers)
        response = conn.getresponse()
        if response.status != 200:
            raise BadgeError({401: 'Auth', 403: 'Auth', 404: 'Missing'}.get(response.status, 'Offline'))
        return json.loads(response.read(1048576))
    finally:
        conn.close()


def caption(image, text):
    w, h = image.size
    draw = ImageDraw.Draw(image)
    height = h//4
    font = _font(FONT_BOLD, min(26, int(height*.6)))
    text = str(text)[:100].replace('\n', ' ')
    while text and font.getlength(text) > w-14:
        text = text[:-1]
    draw.rounded_rectangle((1, h-height, w-2, h-1), radius=height//4, fill='#071427', outline='#4bead0', width=2)
    draw.text((w//2, h-height//2), text, anchor='mm', fill='#a2fff1', font=font)


class Effects:
    def __init__(self, home):
        self.home = home
        self.settings = {}
        self.interval = .5
        self.phase = self.opacity = 0
        self.last_frame = None
        self.process = None
        self.pending = self.message = ''
        self.until = self.retry = self.poll = 0
        self.tiles = {}
        self.states = {}
        self.urls = None
        self.worker = None
        self.canvas = self.profile = self.file_stamp = None

    def close(self):
        proc, self.process = self.process, None
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        self.pending = ''

    def listen(self, proc):
        with proc.stdout:
            for line in proc.stdout:
                try:
                    event = json.loads(line)
                    if event.get('member') == 'Notify' and self.process is proc:
                        self.pending = preview(event['payload']['data'])
                    del event, line
                except (KeyError, ValueError, TypeError, AttributeError):
                    continue

    def notifications(self, enabled, now):
        if not enabled:
            if self.process:
                self.close()
                self.retry = 0
            self.message = ''
            return
        if now >= self.retry and (not self.process or self.process.poll() is not None):
            self.retry = now + 30
            match = "type='method_call',interface='org.freedesktop.Notifications',member='Notify'"
            try:
                self.process = subprocess.Popen(['busctl', '--user', '--json=short', '--match='+match, 'monitor'],
                                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                threading.Thread(target=self.listen, args=(self.process,), daemon=True).start()
            except OSError:
                pass
        if self.pending:
            self.message, self.pending, self.until = self.pending, '', now + 4
        elif now >= self.until:
            self.message = ''

    def poll_states(self, keys, urls=None):
        urls = urls or service_urls()
        values = {}
        counts = None
        for key in keys:
            try:
                if key.startswith('todizzle:'):
                    if counts is None:
                        data = fetch(urlsplit(urls['todizzle']), '/api/checklists',
                                     token_for('todizzle', urls['todizzle']))
                        rows = data['data'] if isinstance(data, dict) else data
                        counts = {str(row['id']): row['unchecked_items_count'] for row in rows
                                  if 'unchecked_items_count' in row}
                    number = key.split(':')[1]
                    values[key] = str(counts[number]) + ' left' if number in counts else 'Missing'
                elif re.fullmatch(r'ha:[a-z0-9_]+\.[a-z0-9_]+', key):
                    data = fetch(urlsplit(urls['ha']), '/api/states/' + key[3:],
                                 token_for('ha', urls['ha']), home_assistant=True)
                    values[key] = str(data['state'])
                else:
                    values[key] = 'Setup'
            except BadgeError as error:
                values[key] = str(error)
            except Exception:
                values[key] = 'Offline'
        if self.urls is None or self.urls == urls:
            self.states = values

    def tick(self, profile, now):
        if not profile or not profile.get('buttons'):
            self.close()
            return False
        config = read_object(self.home / '.deck-effects.json')
        dirty = config != self.settings or (profile != self.profile and bool(config))
        if config.get('art') == 'custom':
            try:
                stamp = os.stat(config['file']).st_mtime_ns if isinstance(config.get('file'), str) else None
            except (ValueError, OSError):
                stamp = None
            dirty |= self.file_stamp != stamp
            self.file_stamp = stamp
        self.settings, self.profile = config, profile
        before = self.message, self.opacity
        self.notifications(sys.platform == 'linux' and config.get('notifications') is True, now)
        self.opacity = 0
        if self.message:
            self.opacity = 1
            if config.get('fade', True):
                amount = min(1, max(0, min(self.until-now, now-self.until+4) / .4))
                self.opacity = max(.02, round(amount*amount*(3-2*amount), 4))
        bindings = config.get('tiles', {})
        keys = {k: v for k, v in bindings.items() if isinstance(v, str) and v} if isinstance(bindings, dict) else {}
        remote = {v for v in keys.values() if v.startswith(('ha:', 'todizzle:'))}
        urls = service_urls() if remote else None
        if urls != self.urls:
            self.urls = urls
            self.states = {}
            self.poll = 0
        if remote and (dirty or now >= self.poll) and not (self.worker and self.worker.is_alive()):
            self.poll = now + 30
            self.worker = threading.Thread(target=self.poll_states, args=(remote, urls), daemon=True)
            self.worker.start()
        local = read_object(self.home / '.deck-status.json') if keys else {}
        tiles = {k: (self.states if v in remote else local).get(v, '...') for k, v in keys.items()}
        overlay_changed = self.tiles != tiles or before != (self.message, self.opacity)
        self.tiles = tiles
        style = config.get('art')
        moving = config.get('motion') and style in ('aurora', 'sunset')
        fps = config.get('fps', 12)
        speed = config.get('speed', 1)
        self.interval = 1 / (fps if fps in (2, 6, 12, 20) else 12) if moving else .5
        if self.message and config.get('fade', True):
            self.interval = min(self.interval, 1/20)
        if moving and self.last_frame is not None:
            self.phase += min(.25, now-self.last_frame) * .45 * (speed if speed in (.5, 1, 2) else 1)
        self.last_frame = now if moving else None
        if dirty or moving:
            cols, rows = profile['button_layout']
            size = (cols*120, rows*120 + (60 if profile.get('touchscreen') else 0))
            self.canvas = None
            if style in ('aurora', 'sunset'):
                self.canvas = scene(style, size, self.phase if moving else 0)
            elif style == 'custom':
                try:
                    if not isinstance(config.get('file'), str):
                        raise ValueError('Invalid image path')
                    with Image.open(config['file']) as src:
                        if src.width * src.height <= 25000000:
                            self.canvas = ImageOps.fit(src.convert('RGB'), size)
                except (KeyError, OSError, TypeError, ValueError, AttributeError, Image.DecompressionBombError):
                    pass
            return True
        return overlay_changed

    def paint(self, image, key):
        if not self.canvas and not self.message and str(key) not in self.tiles:
            return image
        cols, rows = self.profile['button_layout']
        out = image.convert('RGB')
        if self.canvas:
            x, y = ((key-1) % cols)*120, ((key-1)//cols)*120
            box = (x, y, x+120, y+120) if key else (0, rows*120, cols*120, rows*120+60)
            art = self.canvas.crop(box).resize(image.size)
            mask = out.convert('L').point(lambda p: max(0, 186 - p*2))
            if not key:
                # Keep the original caption colors at both edges of the strip.
                band = image.height//4
                mask.paste(0, (0, 0, image.width, band))
                mask.paste(0, (0, image.height-band, image.width, image.height))
            out = Image.composite(art, out, mask)
        if str(key) in self.tiles:
            caption(out, self.tiles[str(key)])
        if not self.message or not self.opacity:
            return out
        strip = self.profile.get('touchscreen')
        zones = strip.get('zones', 0) if strip else 0
        placement = self.settings.get('placement', 'deck')
        overlay = out.copy()
        if key:
            if placement not in ('deck', 'keys', f'key-{key}'):
                return out
            if placement == 'deck' and strip:
                ImageDraw.Draw(overlay).rounded_rectangle(
                    (1, 1, out.width-2, out.height-2), 10, outline='#58ffe0', width=4)
            else:
                message_card(overlay, self.message)
        elif placement in ('strip', 'deck'):
            message_card(overlay, self.message)
        elif zones and placement in [f'zone-{i+1}' for i in range(zones)]:
            n = int(placement.split('-')[1])
            box = ((n-1)*out.width//zones, 0, n*out.width//zones, out.height)
            zone = out.crop(box)
            message_card(zone, self.message)
            overlay.paste(zone, box)
        else:
            return out
        return Image.blend(out, overlay, self.opacity)


def message_card(image, message):
    """Wrap previews inside a single control, preserving its neighbours."""
    w, h = image.size
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((1, 1, w-2, h-2), radius=10, fill='#071427', outline='#4bead0', width=2)
    size = min(24, h//5, max(11, w//8))
    font = _font(FONT_BOLD, size)
    count = max(1, (h-10)//(size+4))
    lines = []
    remaining = message
    while remaining and len(lines) < count:
        end = min(len(remaining), max(1, (w-14)//max(1, size//4)))
        while end > 1 and font.getlength(remaining[:end]) > w-14:
            end -= 1
        if end < len(remaining) and len(lines) == count-1:
            while end > 1 and font.getlength(remaining[:end] + '…') > w-14:
                end -= 1
            lines.append(remaining[:end].rstrip() + '…')
            break
        if end < len(remaining):
            split = remaining.rfind(' ', 0, end+1)
            if split > 0:
                end = split
        lines.append(remaining[:end].rstrip(' ·'))
        remaining = remaining[end:].lstrip(' ·')
    for i, line in enumerate(lines):
        draw.text((w//2, h//2 + (i-(len(lines)-1)/2)*(size+4)), line,
                  anchor='mm', fill='#a2fff1', font=font)
