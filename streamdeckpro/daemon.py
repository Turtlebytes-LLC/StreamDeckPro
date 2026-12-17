"""Orchestrator: composes device, events, rendering, and the watcher."""

import sys
import time
import threading
import logging
from io import BytesIO

from PIL import Image  # noqa: F401 (kept for parity / future use)

from . import config
from .appswitch import watch_pages
from . import rendering
from . import actions
from .logging_setup import setup_logging
from .device import DeviceConnection
from .events import EventDispatcher
from .watcher import FileWatcher
from .profiles import ProfileManager
from .effects import Effects
from .autostart import AutostartManager


class StreamDeckDaemon:
    """Universal daemon supporting all Stream Deck models."""

    def __init__(self):
        self.config = config
        self.paths = ProfileManager(config)
        self.effects = Effects(config.SDP_HOME)
        self.base_images = {}
        self.sent_images = {}
        self.running = False

        self.device = DeviceConnection(config)
        self.events = EventDispatcher(self.paths, actions.execute_script)
        self.watcher = FileWatcher(self.paths, self.device, redraw=self.redraw_all)
        self.autostart = AutostartManager(config)

        self.last_device_check = 0
        self.device_check_interval = 2.0

    # --- rendering -----------------------------------------------------------

    def redraw_all(self, targets=None, *, animation=False):
        """Redraw everything, or only the named targets ('button-N' / 'touch-N')."""
        if not animation:
            if targets is None:
                self.base_images.clear()
            else:
                for name in targets:
                    self.base_images.pop(int(name.split('-')[1]) if name.startswith('button-') else 0, None)
        if targets is None:
            self.update_all_buttons()
            self.update_touchscreen()
            return

        touch_changed = False
        for name in sorted(targets):
            kind, _, num = name.partition('-')
            if kind == 'button':
                self.update_button(int(num))
            elif kind == 'touch':
                touch_changed = True
        if touch_changed:
            self.update_touchscreen()  # the strip is one image

    def _usb_error(self, e):
        """Flag the device as disconnected if e looks like a USB/HID failure."""
        if self.device.device_connected and any(s in str(e).lower() for s in ("hid", "device", "usb")):
            logging.warning("USB communication error detected - device may be disconnected")
            self.device.device_connected = False

    def update_button(self, button_num):
        """Render and push one button. Returns False if the device write failed."""
        deck = self.device.deck
        profile = self.device.device_profile

        if not deck or not hasattr(deck, 'set_key_image'):
            return True
        if not profile or button_num > min(deck.key_count(), profile['buttons']):
            return True

        try:
            if button_num not in self.base_images:
                self.base_images[button_num] = rendering.render_button(
                    button_num, self.paths.BUTTONS_DIR, self.device.get_button_size())
            img = self.effects.paint(self.base_images[button_num], button_num)
            buf = BytesIO()
            img.save(buf, format='JPEG', quality=95)
        except Exception as e:
            logging.error(f"Error rendering button {button_num}: {e}")
            return True  # bad image file, not a device problem

        try:
            data = buf.getvalue()
            if self.sent_images.get(button_num) != data:
                deck.set_key_image(button_num - 1, data)
                self.sent_images[button_num] = data
        except Exception as e:
            logging.error(f"Error setting button {button_num} image: {e}")
            self._usb_error(e)
            return False
        return True

    def update_all_buttons(self):
        profile = self.device.device_profile
        if not profile:
            return

        for button_num in range(1, profile['buttons'] + 1):
            if not self.update_button(button_num):
                break  # device write failed; reconnect logic takes over

    def update_touchscreen(self):
        deck = self.device.deck
        profile = self.device.device_profile

        if not deck or not hasattr(deck, 'set_touchscreen_image'):
            return
        if not profile or not profile.get('touchscreen'):
            return

        ts = profile['touchscreen']
        ts_width = ts['width']
        ts_height = ts['height']
        zone_size = self.device.get_touch_zone_size()

        try:
            if 0 not in self.base_images:
                self.base_images[0] = rendering.compose_touchscreen(
                    self.events.touch_zones, self.paths.TOUCH_DIR, ts_width, ts_height, zone_size,
                    navigation=self.paths.page_settings() if len(self.paths.list_profiles()) > 1 else None,
                )
            img = self.effects.paint(self.base_images[0], 0)
            buf = BytesIO()
            img.save(buf, format='JPEG', quality=95)
        except Exception as e:
            logging.error(f"Error rendering touchscreen: {e}")
            return  # bad image file, not a device problem

        try:
            data = buf.getvalue()
            if self.sent_images.get(0) != data:
                deck.set_touchscreen_image(data, 0, 0, ts_width, ts_height)
                self.sent_images[0] = data
        except Exception as e:
            logging.error(f"Error updating touchscreen: {e}")
            self._usb_error(e)

    # --- connection ----------------------------------------------------------

    def _after_connect(self):
        self.base_images.clear()
        self.sent_images.clear()
        self.events.setup_touch_zones(self.device.device_profile)

    def connect(self):
        if self.device.connect_device(self.events):
            self._after_connect()
            return True
        return False

    def attempt_reconnect(self):
        def on_reconnect():
            self._after_connect()
            self.redraw_all()

        return self.device.attempt_reconnect(self.events, on_reconnect=on_reconnect)

    # --- main loop -----------------------------------------------------------

    def run(self):
        if not self.connect():
            return 1

        self.running = True

        logging.info("Updating button displays...")
        self.update_all_buttons()

        logging.info("Updating touchscreen display...")
        self.update_touchscreen()

        profile = self.device.device_profile or config.DEFAULT_PROFILE

        logging.info("")
        logging.info("=" * 60)
        logging.info(f"Stream Deck Daemon Running - {self.device.device_type or 'Unknown Device'}")
        logging.info("=" * 60)
        logging.info("")
        logging.info(f"Actions directory: {config.SCRIPT_DIR}")
        logging.info("")
        logging.info("Supported gestures for this device:")

        if profile['buttons'] > 0:
            logging.info(f"  Buttons (1-{profile['buttons']}): button-N.sh, button-N-longpress.sh")
        if profile['dials'] > 0:
            logging.info(f"  Dials (1-{profile['dials']}): dial-N-cw.sh, dial-N-ccw.sh, dial-N-press.sh, dial-N-longpress.sh")
        if profile.get('touchscreen'):
            zones = profile['touchscreen'].get('zones', 4)
            logging.info(f"  Touch zones (1-{zones}): touch-N.sh, touch-N-longpress.sh")
            logging.info("  Touch swipe: touch-N-swipe-up/down/left/right.sh")
            logging.info("  Long swipe: longswipe-left.sh, longswipe-right.sh")
        if profile['pedals'] > 0:
            logging.info(f"  Pedals (1-{profile['pedals']}): pedal-N.sh")

        logging.info("")
        logging.info("Press Ctrl+C to exit")
        logging.info("=" * 60)
        logging.info("")

        self.autostart.start()
        threading.Thread(target=watch_pages, args=(self.paths, lambda: self.running), daemon=True).start()

        sample_start = None
        sampled_frames = 0
        try:
            while self.running:
                started = time.monotonic()
                current_time = time.time()

                if current_time - self.last_device_check >= self.device_check_interval:
                    self.last_device_check = current_time

                    device_present = self.device.check_device_presence()

                    if self.device.device_connected and not device_present:
                        logging.warning("Device unplugged - detected via USB enumeration")
                        self.device.device_connected = False
                        if self.device.deck:
                            try:
                                self.device.deck.close()
                            except Exception:
                                pass
                            self.device.deck = None

                    if self.device.device_connected and device_present and not self.device.reader_alive():
                        logging.warning("Input reader stopped - reconnecting")
                        self.device.device_connected = False

                    if not self.device.device_connected and device_present:
                        logging.info("Device detected - attempting reconnection...")
                        if self.attempt_reconnect():
                            logging.info("✓ Successfully reconnected after replug!")

                if not self.device.device_connected:
                    if self.attempt_reconnect():
                        logging.info("✓ Device reconnected successfully!")
                    else:
                        time.sleep(1.0)
                        continue

                try:
                    if self.effects.tick(self.device.device_profile if self.device.deck else None, time.monotonic()):
                        self.redraw_all(animation=True)
                        if self.effects.last_frame is not None and sampled_frames < 60:
                            if sample_start is None:
                                sample_start = started
                            sampled_frames += 1
                            if sampled_frames == 60:
                                logging.info("Animation output averaged %.1f FPS over 60 frames",
                                             59 / (started - sample_start))
                    if self.effects.last_frame is None and sampled_frames < 60:
                        sample_start, sampled_frames = None, 0
                except Exception:
                    logging.exception("Display effects unavailable")

                try:
                    if self.watcher.check_for_file_changes():
                        self.watcher.reload_displays()
                except Exception as e:
                    logging.error(f"Error checking file changes: {e}")

                try:
                    self.watcher.check_brightness_change()
                except Exception as e:
                    logging.error(f"Error checking brightness: {e}")

                try:
                    self.watcher.check_profile_change()
                except Exception as e:
                    logging.error(f"Error checking profile: {e}")

                time.sleep(max(.001, self.effects.interval - (time.monotonic() - started)))
        except KeyboardInterrupt:
            logging.info("Shutting down...")
        finally:
            self.effects.close()
            self.running = False
            self.autostart.stop()
            if self.device.deck:
                try:
                    self.device.deck.reset()
                    self.device.deck.close()
                except Exception as e:
                    logging.debug(f"Error during shutdown: {e}")

        return 0


def main():
    setup_logging()

    config.BUTTONS_DIR.mkdir(parents=True, exist_ok=True)
    config.DIALS_DIR.mkdir(parents=True, exist_ok=True)
    config.TOUCH_DIR.mkdir(parents=True, exist_ok=True)

    daemon = StreamDeckDaemon()
    return daemon.run()


if __name__ == "__main__":
    sys.exit(main())
