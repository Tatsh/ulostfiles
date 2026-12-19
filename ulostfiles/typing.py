"""Typing helpers."""
from __future__ import annotations

from typing import Literal, TypeAlias, TypedDict

__all__ = ('Config', 'Reason')

Reason: TypeAlias = Literal['broken-link', 'missing-program', 'not-installed', 'obsolete', 'stale']
"""Reason an entry is reported."""


class Config(TypedDict, total=False):
    """User configuration file."""

    aliases: dict[str, list[str]]
    """Map of glob patterns to the names of programs that use matching entries."""
    ignore: list[str]
    """Glob patterns of paths to never report, such as ``~/dev*`` or ``.config/foo``."""
