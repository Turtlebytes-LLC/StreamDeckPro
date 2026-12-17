"""Input event dispatch: buttons, dials, touchscreen taps/swipes/long-press.

EventDispatcher owns the transient press/timer/swipe state and maps each
gesture to an action script, which it runs through the injected
`action_runner(script_path, description)` callable.
"""

import time
import logging
import threading


class EventDispatcher:
    def __init__(self, config, action_runner):
        self.config = config
        self.run = action_runner

        self.device_profile = None
        self.touch_zones = []

        self.dial_press_times = {}
        self.dial_longpress_timers = {}
        self.dial_longpress_triggered = {}

        self.button_press_times = {}
        self.button_longpress_timers = {}
        self.button_longpress_triggered = {}

        self.swipe_in_progress = False
        self.swipe_start_x = 0
        self.swipe_start_y = 0
        self.swipe_end_x = 0
        self.swipe_end_y = 0
        self.swipe_last_event_time = 0
        self.swipe_reset_timeout = 1.0
        self.swipe_min_distance = 60  # px; below this a drag is treated as a tap, not a swipe
        self.swipe_completion_timer = None

    def setup_touch_zones(self, device_profile):
        """Configure touchscreen zones based on device profile."""
        self.device_profile = device_profile
        if not device_profile or not device_profile.get("touchscreen"):
            self.touch_zones = []
            return

        ts = device_profile["touchscreen"]
        zone_count = ts.get("zones", 4)
        zone_width = ts["width"] // zone_count

        self.touch_zones = [
            {"x": i * zone_width, "width": zone_width, "name": f"touch-{i+1}"}
            for i in range(zone_count)
        ]
        logging.info(f"Configured {zone_count} touchscreen zones ({zone_width}px each)")

    # --- buttons -------------------------------------------------------------

    def button_callback(self, deck, key, state):
        button_num = key + 1

        if state:  # Pressed down
            self.button_press_times[key] = time.time()
            self.button_longpress_triggered[key] = False

            timer = threading.Timer(0.5, self.trigger_button_longpress, args=(key, button_num))
            timer.daemon = True
            timer.start()
            self.button_longpress_timers[key] = timer

            logging.info(f"Button {button_num} pushed (tracking for long press)")
        else:  # Released
            if key in self.button_longpress_timers:
                self.button_longpress_timers[key].cancel()
                del self.button_longpress_timers[key]

            if key in self.button_press_times:
                longpress_was_triggered = self.button_longpress_triggered.get(key, False)
                del self.button_press_times[key]

                if key in self.button_longpress_triggered:
                    del self.button_longpress_triggered[key]

                if not longpress_was_triggered:
                    script = self.config.BUTTONS_DIR / f"button-{button_num}.sh"
                    logging.info(f"Button {button_num} pressed (short)")
                    self.run(script, f"Button {button_num} Pressed")
                else:
                    logging.info(f"Button {button_num} released (long press already triggered)")

    def trigger_button_longpress(self, key, button_num):
        if key in self.button_press_times and not self.button_longpress_triggered.get(key, False):
            script = self.config.BUTTONS_DIR / f"button-{button_num}-longpress.sh"
            press_duration = time.time() - self.button_press_times[key]
            logging.info(f"Button {button_num} long pressed ({press_duration:.2f}s)")
            self.run(script, f"Button {button_num} Long Press")
            self.button_longpress_triggered[key] = True

    # --- dials ---------------------------------------------------------------

    def trigger_dial_longpress(self, dial, dial_num):
        if dial in self.dial_press_times and not self.dial_longpress_triggered.get(dial, False):
            script = self.config.DIALS_DIR / f"dial-{dial_num}-longpress.sh"
            press_duration = time.time() - self.dial_press_times[dial]
            logging.info(f"Dial {dial_num} long pressed ({press_duration:.2f}s)")
            self.run(script, f"Dial {dial_num} Long Press")
            self.dial_longpress_triggered[dial] = True

    def dial_callback(self, deck, dial, event, value):
        dial_num = dial + 1

        event_name = event.name if hasattr(event, 'name') else str(event)
        logging.debug(f"Dial {dial_num} event: {event_name}, value: {value}")

        if event_name == "TURN":
            if value > 0:
                script = self.config.DIALS_DIR / f"dial-{dial_num}-cw.sh"
                logging.info(f"Dial {dial_num} rotated clockwise")
                self.run(script, f"Dial {dial_num} Rotate CW")
            else:
                script = self.config.DIALS_DIR / f"dial-{dial_num}-ccw.sh"
                logging.info(f"Dial {dial_num} rotated counter-clockwise")
                self.run(script, f"Dial {dial_num} Rotate CCW")

        elif event_name == "PUSH":
            if value:  # pressed down
                self.dial_press_times[dial] = time.time()
                self.dial_longpress_triggered[dial] = False

                timer = threading.Timer(0.5, self.trigger_dial_longpress, args=(dial, dial_num))
                timer.daemon = True
                timer.start()
                self.dial_longpress_timers[dial] = timer

                logging.info(f"Dial {dial_num} pushed (tracking for long press)")
            else:  # released
                if dial in self.dial_longpress_timers:
                    self.dial_longpress_timers[dial].cancel()
                    del self.dial_longpress_timers[dial]

                if dial in self.dial_press_times:
                    longpress_was_triggered = self.dial_longpress_triggered.get(dial, False)
                    del self.dial_press_times[dial]

                    if dial in self.dial_longpress_triggered:
                        del self.dial_longpress_triggered[dial]

                    if not longpress_was_triggered:
                        script = self.config.DIALS_DIR / f"dial-{dial_num}-press.sh"
                        logging.info(f"Dial {dial_num} pressed (short)")
                        self.run(script, f"Dial {dial_num} Press")
                    else:
                        logging.info(f"Dial {dial_num} released (long press already triggered)")

    # --- touchscreen ---------------------------------------------------------

    def touchscreen_callback(self, deck, event_type, value):
        event_name = event_type.name if hasattr(event_type, 'name') else str(event_type)
        current_time = time.time()

        logging.debug(f"Touchscreen event: {event_name}, value: {value}")

        if event_name == "DRAG":
            time_since_last = current_time - self.swipe_last_event_time

            if not self.swipe_in_progress or time_since_last > self.swipe_reset_timeout:
                self.swipe_in_progress = True
                self.swipe_start_x = value.get('x', 0)
                self.swipe_start_y = value.get('y', 0)

            current_x = value.get('x', 0)
            current_x_out = value.get('x_out', current_x)
            self.swipe_end_x = current_x_out
            self.swipe_end_y = value.get('y_out', value.get('y', 0))
            self.swipe_last_event_time = current_time

            if self.swipe_completion_timer:
                self.swipe_completion_timer.cancel()
            self.swipe_completion_timer = threading.Timer(0.2, self._complete_swipe)
            self.swipe_completion_timer.daemon = True
            self.swipe_completion_timer.start()
            return

        if event_name not in ("SHORT", "LONG"):
            return
        if self.swipe_completion_timer:
            self.swipe_completion_timer.cancel()
            self.swipe_completion_timer = None
        if event_name == "SHORT" and self._complete_swipe():
            return
        self.swipe_in_progress = False
        x = value.get('x', 0)
        for zone in self.touch_zones:
            if zone['x'] <= x < zone['x'] + zone['width']:
                title = zone['name'].replace('-', ' ').title()
                suffix, gesture = ('-longpress', 'Long Press') if event_name == "LONG" else ('', 'Tap')
                self.run(self.config.TOUCH_DIR / f"{zone['name']}{suffix}.sh", f"{title} {gesture}")
                break

    def _complete_swipe(self):
        if not self.swipe_in_progress:
            return False
        self.swipe_in_progress = False
        self.swipe_completion_timer = None
        dx = self.swipe_end_x - self.swipe_start_x
        dy = self.swipe_end_y - self.swipe_start_y
        # Allow a shorter downward stroke only for the media action.
        # Never lower the threshold on another zone or a reassigned script.
        if 35 <= dy <= self.swipe_min_distance and dy > 1.5 * abs(dx):
            for zone in self.touch_zones:
                if zone['x'] <= self.swipe_start_x < zone['x'] + zone['width']:
                    script = self.config.TOUCH_DIR / f"{zone['name']}-swipe-down.sh"
                    try:
                        if b'/sdp-media.sh" play-pause' in script.read_bytes():
                            self._execute_swipe(dx, dy)
                            return True
                    except OSError:
                        pass
                    break
        if max(abs(dx), abs(dy)) <= self.swipe_min_distance:
            return False
        self._execute_swipe(dx, dy)
        return True

    def _execute_swipe(self, dx, dy):
        # A near diagonal is too ambiguous for a shortcut, including at the edges.
        if max(abs(dx), abs(dy)) <= 1.25 * min(abs(dx), abs(dy)):
            return
        start_x = self.swipe_start_x

        if not self.touch_zones:
            return
        horizontal = abs(dx) > abs(dy)
        if horizontal:
            direction = 'right' if dx > 0 else 'left'
        else:
            direction = 'down' if dy > 0 else 'up'

        first, last = self.touch_zones[0], self.touch_zones[-1]
        # The Plus can report a full sweep after only 70 pixels.
        outer = first if dx > 0 else last
        inward = outer['x'] <= start_x < outer['x'] + outer['width']
        if horizontal and first != last and inward:
            if hasattr(self.config, 'navigate') and self.config.navigate(direction):
                logging.info("Page swipe %s: x=%d to %d", direction, start_x, start_x + dx)
                return
            if abs(dx) >= outer['width']:
                self.run(self.config.TOUCH_DIR / f"longswipe-{direction}.sh", f"Long Swipe {direction.title()}")
                return

        logging.info("Local swipe %s: x=%d to %d", direction, start_x, start_x + dx)
        for zone in self.touch_zones:
            if zone['x'] <= start_x < zone['x'] + zone['width']:
                title = zone['name'].replace('-', ' ').title()
                script = self.config.TOUCH_DIR / f"{zone['name']}-swipe-{direction}.sh"
                self.run(script, f"{title} Swipe {direction.title()}")
                break
