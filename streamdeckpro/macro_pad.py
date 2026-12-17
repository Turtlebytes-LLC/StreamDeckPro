"""Visible, focused rehearsal surface. No background keyboard listener."""

from PyQt6.QtCore import QEvent, Qt, QTimer
from PyQt6.QtWidgets import QApplication, QLabel, QWidget

MODIFIERS = [(Qt.KeyboardModifier.ControlModifier, 'ctrl'), (Qt.KeyboardModifier.AltModifier, 'alt'),
             (Qt.KeyboardModifier.ShiftModifier, 'shift'), (Qt.KeyboardModifier.MetaModifier, 'super')]
ALIASES = {'return': 'enter', 'escape': 'esc', 'period': 'dot', 'quoteleft': 'grave',
           'bracketleft': 'leftbrace', 'bracketright': 'rightbrace'}
SHIFTED = dict(zip('!@#$%^&*()_+{}|:"<>?~', '1234567890-=[]\\;\',./`'))
PUNCT = dict(zip('-=[]\\;\',./`', 'minus equal leftbrace rightbrace backslash semicolon apostrophe comma dot slash grave'.split()))


def chord(event):
    name = (Qt.Key(event.key()).name or 'unknown').removeprefix('Key_').lower()
    if name == 'backtab':
        name = 'tab'
    if name in ('control', 'shift', 'alt', 'meta', 'altgr', 'unknown'):
        return None
    mods = [key for flag, key in MODIFIERS if event.modifiers() & flag]
    text = event.text()
    if 'shift' in mods and text in SHIFTED:
        text = SHIFTED[text]
        name = PUNCT.get(text, text)
    return mods + [ALIASES.get(name, name)]


class Pad(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('StreamDeckPro · Record macro')
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.steps = []
        self.drag = None
        self.move = None
        self.scroll = [0, 0]
        self.banner = QLabel(self)
        self.banner.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.banner.setStyleSheet('background:#391629;color:white;padding:14px;border:2px solid #ff7899;border-radius:10px')
        self.message()

    def message(self):
        self.banner.setText(f'● Recording   ·   {len(self.steps)} steps   ·   Press dial to save   ·   Hold or Ctrl+Shift+Esc to cancel\n'
                            'Practice here. Input stays on this surface. Do not enter passwords.')
        self.banner.adjustSize()
        self.banner.move(20, 20)

    def paintEvent(self, event):
        from PyQt6.QtGui import QPainter, QColor
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(10, 14, 30, 36))
        painter.end()

    def event(self, event):
        # QWidget normally consumes Tab for focus traversal.
        if event.type() == QEvent.Type.KeyPress:
            self.keyPressEvent(event)
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        keys = chord(event)
        if keys == ['ctrl', 'shift', 'esc']:
            self.close()
            return
        if keys:
            self.flush_move()
            self.steps.append({'keys': keys})
            self.message()

    def mouseMoveEvent(self, event):
        if not self.drag:
            self.move = point(event)

    def flush_move(self):
        if self.move:
            self.steps.append({'at': self.move})
            self.move = None

    def mousePressEvent(self, event):
        buttons = [Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton]
        if event.button() in buttons:
            self.move = None
            self.drag = {'button': buttons.index(event.button()), 'at': point(event)}

    def mouseReleaseEvent(self, event):
        if self.drag:
            end = point(event)
            if end != self.drag['at']:
                self.drag['end'] = end
            self.steps.append(self.drag)
            self.drag = None
            self.message()

    def wheelEvent(self, event):
        self.flush_move()
        delta = event.angleDelta()
        self.scroll[0] += delta.x()
        self.scroll[1] += delta.y()
        wheel = [int(amount / 120) for amount in self.scroll]
        self.scroll = [amount - ticks * 120 for amount, ticks in zip(self.scroll, wheel)]
        if any(wheel):
            self.steps.append({'wheel': wheel})
            self.message()


def point(event):
    pos = event.globalPosition().toPoint()
    return [pos.x(), pos.y()]


def record(finish):
    app = QApplication(['StreamDeckPro-Macro'])
    app.setDesktopFileName('StreamDeckPro-Macro')
    pad = Pad()
    saved = []

    def check():
        if finish.exists():
            if finish.read_text() == 'save':
                pad.flush_move()
                saved.extend(pad.steps)
            app.quit()

    timer = QTimer()
    timer.timeout.connect(check)
    timer.start(80)
    QTimer.singleShot(300000, app.quit)
    pad.showFullScreen()
    pad.setFocus()
    app.exec()
    return saved
