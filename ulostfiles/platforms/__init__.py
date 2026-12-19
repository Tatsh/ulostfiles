"""Operating system and package manager support."""
from __future__ import annotations

from .base import PackageDatabase, Platform, SearchDirs
from .macos import MacOSPlatform
from .portage import PortageDatabase
from .xdg import LinuxPlatform, XDGPlatform

__all__ = ('LinuxPlatform', 'MacOSPlatform', 'PackageDatabase', 'Platform', 'PortageDatabase',
           'SearchDirs', 'XDGPlatform')
