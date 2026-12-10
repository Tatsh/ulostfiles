"""Operating system and package manager support."""
from __future__ import annotations

from .base import PackageDatabase, Platform, SearchDirs
from .portage import PortageDatabase
from .xdg import LinuxPlatform, XDGPlatform

__all__ = ('LinuxPlatform', 'PackageDatabase', 'Platform', 'PortageDatabase', 'SearchDirs',
           'XDGPlatform')
