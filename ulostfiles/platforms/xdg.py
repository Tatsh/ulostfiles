"""Platforms following the XDG Base Directory specification and the FHS."""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, ClassVar
import contextlib
import os
import re
import sys

from typing_extensions import override
import platformdirs

from .base import Platform, SearchDirs

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

__all__ = ('LinuxPlatform', 'XDGPlatform')

# Only the entry directly under a namespace directory identifies an application. Deeper files
# (Firejail profiles, icon themes, bundled data) are often named after applications that are not
# installed.
_INSTALLED_NAME_RE = re.compile(
    r'/(?:usr/(?:local/)?)?(?:s?bin|libexec|lib(?:32|64)?(?:/python[\d.]+/site-packages)?'
    r'|share(?:/(?:applications|config\.kcfg|dbus-1/services|knotifications[56]|kxmlgui5'
    r'|locale/[^/]+/LC_MESSAGES|metainfo))?)/([^/]+)'
    r'|/(?:etc(?:/xdg)?|opt)/([^/]+)')
_DESKTOP_NAME_RE = re.compile(r'(?:Name|StartupWMClass)\s*=\s*(.+)')
_MOUNT_FIELDS = 4


class XDGPlatform(Platform):
    """
    Platform with XDG base and user directories and an FHS-like file system layout.

    This platform is supported on every system as a fallback. Applications on any system may use
    the XDG base directories. Other platforms subclass :py:class:`XDGPlatform`.
    """

    standard_entries: ClassVar[Mapping[str, tuple[str, ...]]] = {
        'cache': ('thumbnails',),
        'config': ('*-mimeapps.list', 'autostart', 'environment.d', 'menus', 'mimeapps.list',
                   'user-dirs.*'),
        'data': ('Trash', 'applications', 'desktop-directories', 'fonts', 'icons', 'keyrings',
                 'mime', 'recently-used.xbel*', 'sounds', 'themes'),
        'home': ('.ICEauthority', '.Trash-*', '.Xdefaults', '.Xresources', '.cache', '.config',
                 '.directory', '.dmrc', '.face', '.face.icon', '.fonts', '.hidden', '.icons',
                 '.local', '.pam_environment', '.profile', '.themes', '.var', '.xprofile',
                 '.xsession', '.xsession-errors*', '.xsessionrc'),
    }
    system_dirs: ClassVar[tuple[str, ...]] = ('/etc', '/opt', '/usr/lib', '/usr/lib64',
                                              '/usr/libexec', '/usr/local/lib')
    """Directories whose entries are installed files, in addition to the XDG system directories."""
    @override
    def candidate_dirs(self) -> dict[str, Path]:
        """
        Get the XDG base directories, the Flatpak application directory, and the home directory.

        Returns
        -------
        dict[str, Path]
            Map of kinds to directories.
        """
        return {
            'cache': self.xdg_home('XDG_CACHE_HOME', '.cache'),
            'config': self.xdg_home('XDG_CONFIG_HOME', '.config'),
            'data': self.xdg_home('XDG_DATA_HOME', '.local/share'),
            'flatpak': self.home / '.var' / 'app',
            'home': self.home,
            'state': self.xdg_home('XDG_STATE_HOME', '.local/state')
        }

    @override
    def excluded_paths(self) -> frozenset[Path]:
        return frozenset({
            platformdirs.user_desktop_path(),
            platformdirs.user_documents_path(),
            platformdirs.user_downloads_path(),
            platformdirs.user_music_path(),
            platformdirs.user_pictures_path(),
            platformdirs.user_projects_path(),
            platformdirs.user_publicshare_path(),
            platformdirs.user_templates_path(),
            platformdirs.user_videos_path()
        })

    def data_dirs(self) -> tuple[Path, ...]:
        """
        Get the XDG system data directories.

        Returns
        -------
        tuple[Path, ...]
            Directories from ``XDG_DATA_DIRS``.
        """
        return tuple(
            Path(p) for p in (self.environ.get('XDG_DATA_DIRS') or '/usr/local/share:/usr/share'
                              ).split(os.pathsep) if p)

    @override
    def iter_application_names(self) -> Iterator[tuple[str, str]]:
        """
        Iterate the ``Name`` and ``StartupWMClass`` values of desktop entry files.

        Desktop entry files are read from the ``applications`` directory of every system data
        directory and the user data directory.

        Yields
        ------
        tuple[str, str]
            Value and the path of the desktop entry file.
        """
        for directory in (*self.data_dirs(), self.xdg_home('XDG_DATA_HOME', '.local/share')):
            for desktop in sorted((directory / 'applications').glob('*.desktop')):
                in_entry = False
                with contextlib.suppress(OSError):
                    for line in desktop.read_text(encoding='utf-8', errors='replace').splitlines():
                        if line.startswith('['):
                            in_entry = line.strip() == '[Desktop Entry]'
                        elif in_entry and (m := _DESKTOP_NAME_RE.match(line)):
                            yield m[1].strip(), str(desktop)

    @override
    def installed_name(self, path: str) -> str | None:
        return (m[1] or m[2]) if (m := _INSTALLED_NAME_RE.fullmatch(path)) else None

    @override
    @classmethod
    def is_supported(cls) -> bool:
        return True

    @override
    def search_dirs(self) -> SearchDirs:
        return SearchDirs(
            files=(*(Path(p)
                     for p in (self.environ.get('XDG_CONFIG_DIRS') or '/etc/xdg').split(os.pathsep)
                     if p), *self.data_dirs(), *(Path(p) for p in self.system_dirs)),
            programs=(*(Path(p) for p in self.environ.get('PATH', '').split(os.pathsep) if p),
                      Path('/var/lib/flatpak/app'),
                      self.xdg_home('XDG_DATA_HOME', '.local/share') / 'flatpak' / 'app'))

    def xdg_home(self, variable: str, default: str) -> Path:
        """
        Get a user XDG base directory.

        Parameters
        ----------
        variable : str
            Environment variable such as ``XDG_CONFIG_HOME``.
        default : str
            Path relative to the home directory used when the variable is unset, empty, or
            relative.

        Returns
        -------
        Path
            The value of the variable if it is an absolute path, otherwise ``default`` under the
            home directory.
        """
        if (value := self.environ.get(variable)) and (path := Path(value)).is_absolute():
            return path
        return self.home / default


class LinuxPlatform(XDGPlatform):
    """Linux."""

    aliases: ClassVar[Mapping[str, tuple[str, ...]]] = {
        '*.kate-swp': ('kate',),
        'bookmarksrunner': ('plasma-workspace',),
        'kcmfonts': ('plasma-workspace',),
        'kcminput*': ('plasma-desktop',),
        'kcookiejar*': ('kio',),
        'kdebug*': ('kdebugsettings',),
        'kdeglobals': ('kded5', 'kded6', 'plasmashell'),
        'kdirselect*': ('kio',),
        'kglobalshortcuts*': ('kglobalacceld',),
        'ksplash*': ('ksplashqml',),
        'ksslcertificatemanager': ('kio',),
        'ksycoca*': ('kservice',),
        'kuriikwsfilterrc': ('kio',),
        'kxkbrc': ('plasma-desktop',),
        'lo_kde5filepickerrc': ('libreoffice',),
        'mozilla': ('firefox', 'seamonkey', 'thunderbird'),
        'org.kde.*': ('plasmashell',),
        'pki': ('chromium', 'google-chrome', 'nss'),
        'plasmadiscoverupdates': ('discover',),
        'plasmasessionrestore*': ('plasma-workspace',),
        'powermanagementprofilesrc': ('powerdevil',),
        'project-outfox': ('outfox',),
        'qtshadercache-*': ('qtbase', 'qtcore'),
        'startupconfig*': ('plasma-workspace',),
    }
    mounts = Path('/proc/self/mounts')
    """Mount table."""
    @override
    def has_atime(self, path: Path) -> bool:
        """
        Check if the file system of a path records access times.

        Parameters
        ----------
        path : Path
            Path on the file system.

        Returns
        -------
        bool
            ``False`` if the last mount covering the path uses ``noatime``. ``True`` otherwise,
            including when the mount table cannot be read.
        """
        try:
            lines = self.mounts.read_text(encoding='utf-8').splitlines()
        except OSError:
            return True
        resolved = path.resolve()
        best: tuple[int, bool] = (-1, True)
        for line in lines:
            if len(fields := line.split()) < _MOUNT_FIELDS:
                continue
            mount_point = Path(fields[1].replace('\\040', ' '))
            if resolved.is_relative_to(mount_point) and len(mount_point.parts) >= best[0]:
                best = (len(mount_point.parts), 'noatime' not in fields[3].split(','))
        return best[1]

    @override
    @classmethod
    def is_supported(cls) -> bool:
        return sys.platform == 'linux'
