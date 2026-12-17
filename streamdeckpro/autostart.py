"""Boot-time pollers the daemon owns.

Scripts listed one-per-line in the ``.autostart`` file (repo root) are launched
detached when the daemon starts and terminated when it exits - use it for
long-running status listeners (CPU sparkline, sysinfo bars) that should poll
continuously instead of waiting for a tap. Blank lines and ``#`` comments are
ignored; each line is ``<script> [args...]`` with the path relative to SDP_HOME.
"""

import os
import shlex
import signal
import logging
import subprocess

from .actions import script_command


class AutostartManager:
    def __init__(self, config):
        self.config = config
        self.procs = []

    def _entries(self):
        """Yield (path, args) for each runnable line in the autostart file."""
        f = self.config.AUTOSTART_FILE
        if not f.exists():
            return
        for line in f.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            script, *args = shlex.split(line)
            path = self.config.SDP_HOME / script
            yield path, args

    def start(self):
        env = {**os.environ, "SDP_HOME": str(self.config.SDP_HOME)}
        try:
            entries = list(self._entries())
        except Exception as e:
            logging.error(f"Could not read autostart file: {e}")
            return

        for path, args in entries:
            if not path.exists():
                logging.warning(f"Autostart script not found: {path}")
                continue
            if not os.access(path, os.X_OK):
                os.chmod(path, 0o755)
            try:
                proc = subprocess.Popen(
                    [*script_command(path), *args],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                    env=env,
                )
                self.procs.append(proc)
                logging.info(f"Autostart: {path.name} {' '.join(args)} (pid {proc.pid})")
            except Exception as e:
                logging.error(f"Autostart failed for {path}: {e}")

    def stop(self):
        for proc in self.procs:
            try:
                if os.name == "nt":
                    proc.terminate()
                else:
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
            except ProcessLookupError:
                pass
            except Exception as e:
                logging.debug(f"Autostart stop error (pid {proc.pid}): {e}")
        self.procs = []
