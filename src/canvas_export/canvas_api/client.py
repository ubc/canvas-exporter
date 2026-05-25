"""Thin wrapper around the `canvasapi` package.

Centralises Canvas instance construction so the rest of the code doesn't need
to know about the `canvasapi.Canvas` class directly. Keeps token handling and
URL normalisation in one place.
"""

from __future__ import annotations

from typing import Any

from canvas_export.config import CanvasApiConfig


def make_canvas(cfg: CanvasApiConfig) -> Any:
    """Build a `canvasapi.Canvas` from `CanvasApiConfig`.

    Imported lazily so unit tests can stub the module without the real
    dependency installed.
    """
    from canvasapi import Canvas

    return Canvas(cfg.base_url.rstrip("/"), cfg.token)
