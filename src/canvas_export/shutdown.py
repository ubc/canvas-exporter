"""Process-wide cooperative shutdown event.

A single ``threading.Event`` shared by every command driver so that the
SIGINT/SIGTERM handler installed in ``canvas_export.cli`` can be observed
by parallel workers in any subcommand without creating an import cycle
between ``cli`` and the modules it imports.
"""

from __future__ import annotations

import threading

shutdown_event = threading.Event()
