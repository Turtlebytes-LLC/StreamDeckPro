"""Profile-aware path resolution.

Filesystem-as-config, one directory tree per profile:

    profiles/<name>/{buttons,dials,touchscreen}/

The active profile is named in the ``.profile`` file at the repo root. When
``.profile`` is absent, empty, or names ``default``, element directories fall
back to the legacy top-level ``buttons/``, ``dials/``, ``touchscreen/`` dirs so
phase-1 setups keep working with zero migration.

``ProfileManager`` duck-types as the config module for path purposes: it
exposes ``BUTTONS_DIR``/``DIALS_DIR``/``TOUCH_DIR`` as live properties reflecting
the active profile and delegates every other attribute to the wrapped config.
That lets the daemon hand one object to the event dispatcher, watcher, and
renderer wherever they previously read ``config``.
"""

import json
import logging

from .page_controls import resolve_group, page_root


class ProfileManager:
    DEFAULT = "default"

    def __init__(self, config):
        # object.__setattr__ so __getattr__ delegation never sees a missing _config
        object.__setattr__(self, "_config", config)

    # --- active profile ------------------------------------------------------

    def active_profile_name(self):
        """Name in .profile, or 'default' when absent/empty."""
        f = self._config.PROFILE_FILE
        try:
            if f.exists():
                name = f.read_text().strip()
                if name:
                    return name
        except Exception as e:
            logging.debug(f"Could not read profile file: {e}")
        return self.DEFAULT

    def _profile_root(self):
        name = self.active_profile_name()
        try:
            return page_root(self, name)
        except (ValueError, OSError):
            return self.SDP_HOME

    def _group(self, group):
        try:
            return resolve_group(self, self.active_profile_name(), group)
        except (ValueError, OSError):
            return self._profile_root() / group

    def list_profiles(self):
        """['default', ...named profiles...] sorted, default always first."""
        names = [self.DEFAULT]
        profiles_dir = self._config.PROFILES_DIR
        if profiles_dir.is_dir():
            names += sorted(p.name for p in profiles_dir.iterdir() if p.is_dir())
        return names

    def page_settings(self):
        try:
            settings = json.loads((self.SDP_HOME / '.deck-pages.json').read_text())
            return settings if isinstance(settings, dict) else {}
        except (OSError, ValueError):
            return {}

    def navigate(self, direction):
        """Return False to dispatch the page's existing long-swipe script."""
        settings = self.page_settings()
        mode = settings.get(direction, 'previous' if direction == 'left' else 'next')
        if mode not in ('next', 'previous'):
            return False
        names = self.list_profiles()
        if len(names) < 2:
            return False
        order = settings.get('order', [])
        pages = list(dict.fromkeys(n for n in order if n in names)) if isinstance(order, list) else []
        pages.extend(n for n in names if n not in pages)
        current = self.active_profile_name()
        if current in pages:
            offset = 1 if mode == 'next' else -1
            self.PROFILE_FILE.write_text(pages[(pages.index(current) + offset) % len(pages)])
        return True

    # --- profile-aware element dirs (override the wrapped config) ------------

    @property
    def BUTTONS_DIR(self):
        return self._group("buttons")

    @property
    def DIALS_DIR(self):
        return self._group("dials")

    @property
    def TOUCH_DIR(self):
        return self._group("touchscreen")

    # --- everything else is the wrapped config -------------------------------

    def __getattr__(self, item):
        return getattr(self._config, item)
