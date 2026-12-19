"""macOS."""
from __future__ import annotations

from fnmatch import fnmatchcase
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar
from xml.parsers.expat import ExpatError
import contextlib
import platform
import plistlib
import re
import sys

from typing_extensions import override

from .base import SearchDirs
from .xdg import XDGPlatform

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

__all__ = ('MacOSPlatform',)

_APPLE_ENTRIES = ('*.com.apple.*', '.DS_Store', '.SiriTodayViewExtension', '.localized',
                  'ContextStoreAgent*', 'TodayExtensionSharingDefaults', 'accountsd',
                  'askpermissiond*', 'ckkeyrolld*', 'com.apple.*', 'familycircled*', 'icdd',
                  'mbuseragent*')
_BUNDLE_KEYS = ('CFBundleDisplayName', 'CFBundleExecutable', 'CFBundleIdentifier', 'CFBundleName')
_BUNDLE_PREFIX_RE = re.compile(r'^(?:[0-9A-Z]{10}\.)?(?:groups?\.)?')
_BUNDLE_SUFFIXES = frozenset({'.app', '.appex', '.framework', '.xpc'})
_DOMAIN_KINDS = ('containers', 'preferences')
_DOMAIN_RE = re.compile(r'([a-z]{2,6})\.([a-z0-9-]+)(?:\.([^.]+))?(?:\..*)?')
_HELPER_GLOBS = ('Contents/Applications/*.app', 'Contents/Frameworks/*.framework',
                 'Contents/Library/LoginItems/*.app', 'Contents/PlugIns/*.appex',
                 'Contents/XPCServices/*.xpc')
_LIBRARY_DIRS = {
    'application-scripts': 'Application Scripts',
    'application-support': 'Application Support',
    'caches': 'Caches',
    'containers': 'Containers',
    'cookies': 'Cookies',
    'group-containers': 'Group Containers',
    'http-storages': 'HTTPStorages',
    'launch-agents': 'LaunchAgents',
    'logs': 'Logs',
    'preferences': 'Preferences',
    'saved-application-state': 'Saved Application State',
    'webkit': 'WebKit'
}
_MAX_DEPTH = 3
_OBSOLETE_APPLE_ENTRIES: Mapping[str, tuple[int, ...]] = {
    'com.apple.aperture': (10, 14),
    'com.apple.aperture.*': (10, 14),
    'com.apple.dashboard': (10, 14),
    'com.apple.dashboard.*': (10, 14),
    'com.apple.frontrow': (10, 6),
    'com.apple.frontrow.*': (10, 6),
    'com.apple.grab': (10, 13),
    'com.apple.iphoto': (10, 14),
    'com.apple.iphoto.*': (10, 14),
    'com.apple.isync': (10, 6),
    'com.apple.isync.*': (10, 6),
    'com.apple.itunes': (10, 14),
    'com.apple.itunes.*': (10, 14),
    'com.apple.ituneshelper': (10, 14),
    'com.apple.networkutility': (11,),
    'com.apple.quicktimeplayer': (10, 14),
    'com.apple.share.facebook.*': (10, 13),
    'com.apple.share.linkedin.*': (10, 13),
    'com.apple.share.sinaweibo.*': (10, 13),
    'com.apple.share.system.add-to-aperture': (10, 14),
    'com.apple.share.tencentweibo.*': (10, 13),
    'com.apple.share.twitter.*': (10, 13),
    'com.apple.share.video.upload-*': (10, 13),
}
_OBSOLETE_SUFFIX_RE = re.compile(r'\.(?:binarycookies|plist|savedstate)$')
_PREFIXES = (Path('/opt/homebrew'), Path('/opt/local'), Path('/usr/local'))
_SHARED_DOMAINS = frozenset({
    'com.github', 'com.gitlab', 'com.googlecode', 'io.github', 'io.gitlab', 'net.sourceforge',
    'org.sourceforge'
})


def _bundle_info(bundle: Path) -> dict[str, Any]:
    info_path = (bundle / 'Resources' / 'Info.plist' if bundle.suffix == '.framework' else bundle /
                 'Contents' / 'Info.plist')
    try:
        with info_path.open('rb') as f:
            info = plistlib.load(f)
    except (ExpatError, OSError, ValueError):
        return {}
    return info if isinstance(info, dict) else {}


def _domain(identifier: str) -> str | None:
    if not (m := _DOMAIN_RE.fullmatch(_BUNDLE_PREFIX_RE.sub('', identifier).lower())):
        return None
    domain = f'{m[1]}.{m[2]}'
    if domain in _SHARED_DOMAINS:
        return f'{domain}.{m[3]}' if m[3] else None
    return domain


def _iter_bundles(directory: Path, depth: int = 1) -> Iterator[tuple[Path, Path]]:
    with contextlib.suppress(OSError):
        for entry in sorted(directory.iterdir()):
            if entry.suffix == '.app':
                yield entry, entry
                yield from ((entry, helper) for pattern in _HELPER_GLOBS
                            for helper in sorted(entry.glob(pattern)))
            elif (depth < _MAX_DEPTH and entry.suffix not in _BUNDLE_SUFFIXES and entry.is_dir()
                  and not entry.is_symlink()):
                yield from _iter_bundles(entry, depth + 1)


class MacOSPlatform(XDGPlatform):
    """
    macOS.

    Entries of ``~/Library`` directories such as ``Application Support``, ``Caches``, and
    ``Preferences`` are candidates in addition to the XDG directories. The ``~/Library``
    directories are always under the home directory, including when running as root. System
    directories such as
    ``/Library`` are only read to identify installed software.
    """

    standard_entries: ClassVar[Mapping[str, tuple[str, ...]]] = {
        **XDGPlatform.standard_entries,
        **dict.fromkeys(_LIBRARY_DIRS, _APPLE_ENTRIES),
        'application-support':
            (*_APPLE_ENTRIES, 'AddressBook', 'Animoji', 'App Store', 'AskPermission',
             'CallHistoryDB', 'CallHistoryTransactions', 'CloudDocs', 'CoreParsec', 'CrashReporter',
             'DiskImages', 'Dock', 'FaceTime', 'FileProvider', 'Knowledge', 'MobileSync',
             'Packages', 'Quick Look', 'SyncServices', 'TrustedPeersHelper', 'iCloud'),
        'caches': (*_APPLE_ENTRIES, 'AAProfilePicture_*', 'AMSDataMigratorTool', 'Animoji',
                   'AudioUnitCache', 'MobileActivation', 'TemporaryItems', 'iCloudUserNotification',
                   'storeassetd', 'storedownloadd'),
        'cookies': (*_APPLE_ENTRIES, 'Cookies.binarycookies', 'HSTS.plist'),
        'group-containers': (*_APPLE_ENTRIES, 'group.is.workflow.*'),
        'home': (*XDGPlatform.standard_entries['home'], '.CFUserTextEncoding', '.DS_Store',
                 '.Trash', '.localized', 'Applications', 'Library'),
        'logs': (*_APPLE_ENTRIES, 'Assistant', 'DiagnosticReports', 'PhotosUpgrade.aapbz*',
                 'SMSMigrator'),
        'preferences': (
            *_APPLE_ENTRIES, '.GlobalPreferences*', 'ByHost', 'MobileMeAccounts.plist',
            'UITextInputContextIdentifiers.plist', 'loginwindow.plist', 'org.cups.*', 'pbs.plist'),
        'webkit': (*_APPLE_ENTRIES, 'Databases', 'LocalStorage', 'MediaKeys'),
    }

    def __init__(self, home: Path, environ: Mapping[str, str]) -> None:
        super().__init__(home, environ)
        self.release = tuple(int(n) for n in platform.mac_ver()[0].split('.') if n.isdigit())
        """Numeric components of the running macOS version, empty when unknown."""

    def application_dirs(self) -> tuple[Path, ...]:
        """
        Get the directories of application bundles.

        Bundles in subdirectories up to three levels deep, such as ``/Applications/Utilities``,
        are included.

        Returns
        -------
        tuple[Path, ...]
            Directories.
        """
        return (Path('/Applications'), Path('/System/Applications'),
                Path('/System/Library/CoreServices'), self.home / 'Applications')

    @override
    def candidate_dirs(self) -> dict[str, Path]:
        """
        Get the XDG directories and the ``~/Library`` directories of application data.

        Returns
        -------
        dict[str, Path]
            Map of kinds to directories.
        """
        library = self.home / 'Library'
        return {
            **super().candidate_dirs(),
            **{
                kind: library / name
                for kind, name in _LIBRARY_DIRS.items()
            }
        }

    @override
    def data_dirs(self) -> tuple[Path, ...]:
        """
        Get the XDG system data directories and the data directories of Homebrew and MacPorts.

        Returns
        -------
        tuple[Path, ...]
            Directories.
        """
        dirs = super().data_dirs()
        return (*dirs, *(d for p in _PREFIXES if (d := p / 'share') not in dirs))

    @override
    def domain(self, path: Path) -> str | None:
        """
        Get the vendor domain of an entry in ``~/Library/Containers`` or ``~/Library/Preferences``.

        Parameters
        ----------
        path : Path
            Candidate entry such as ``~/Library/Preferences/com.example.App.plist``.

        Returns
        -------
        str | None
            The first two components of a reverse-DNS name, such as ``com.example``, or the first
            three for a shared domain such as ``io.github``. A team identifier or ``group.`` or
            ``groups.`` prefix is ignored. Other entries produce ``None``.
        """
        library = self.home / 'Library'
        if path.parent not in {library / _LIBRARY_DIRS[kind] for kind in _DOMAIN_KINDS}:
            return None
        return _domain(path.name.removesuffix('.plist'))

    def domain_dirs(self) -> tuple[Path, ...]:
        """
        Get the directories of application bundles whose identifiers provide vendor domains.

        Unlike :py:meth:`application_dirs`, system directories such as ``/System/Applications``
        are excluded.

        Returns
        -------
        tuple[Path, ...]
            Directories.
        """
        return Path('/Applications'), self.home / 'Applications'

    @override
    def excluded_paths(self) -> frozenset[Path]:
        return frozenset(self.home / name for name in ('Desktop', 'Documents', 'Downloads',
                                                       'Movies', 'Music', 'Pictures', 'Public'))

    @override
    def iter_application_names(self) -> Iterator[tuple[str, str]]:
        """
        Iterate the names of application bundles and the names in their ``Info.plist`` files.

        Login items, extensions, and XPC services inside a bundle are included, as are names from
        XDG desktop entry files.

        Yields
        ------
        tuple[str, str]
            Name and the path of the desktop entry file or bundle.
        """
        yield from super().iter_application_names()
        for directory in self.application_dirs():
            for app, bundle in _iter_bundles(directory):
                if bundle == app:
                    yield app.stem, str(app)
                if bundle.suffix != '.framework':
                    info = _bundle_info(bundle)
                    yield from ((value, str(bundle)) for key in _BUNDLE_KEYS
                                if isinstance(value := info.get(key), str) and value)

    @override
    def iter_domains(self) -> Iterator[tuple[str, str]]:
        """
        Iterate the vendor domains of bundle identifiers in :py:meth:`domain_dirs`.

        Helper applications, login items, extensions, and XPC services inside an application
        bundle are included. Frameworks are excluded.

        Yields
        ------
        tuple[str, str]
            Domain and the path of the bundle.
        """
        for directory in self.domain_dirs():
            for _, bundle in _iter_bundles(directory):
                if (bundle.suffix != '.framework' and isinstance(
                        identifier := _bundle_info(bundle).get('CFBundleIdentifier'), str)
                        and (domain := _domain(identifier))):
                    yield domain, str(bundle)

    @override
    @classmethod
    def is_supported(cls) -> bool:
        return sys.platform == 'darwin'

    @override
    def missing_program(self, path: Path) -> str | None:
        """
        Get the missing program of a launch agent in ``~/Library/LaunchAgents``.

        Parameters
        ----------
        path : Path
            Candidate entry.

        Returns
        -------
        str | None
            The ``Program`` value or the first ``ProgramArguments`` value if it is an absolute path
            that does not exist, otherwise ``None``.
        """
        if (path.parent != self.home / 'Library' / _LIBRARY_DIRS['launch-agents']
                or path.suffix != '.plist'):
            return None
        try:
            with path.open('rb') as f:
                agent = plistlib.load(f)
        except (ExpatError, OSError, ValueError):
            return None
        match agent:
            case {
                'Program': str(program)
            } | {
                'ProgramArguments': [str(program), *_]
            } if ((executable := Path(program)).is_absolute() and not executable.exists()):
                return program
            case _:
                return None

    @override
    def obsolete(self, path: Path) -> str | None:
        """
        Get why an entry of a removed Apple application or service is obsolete.

        Parameters
        ----------
        path : Path
            Candidate entry such as ``~/Library/Preferences/com.apple.iTunes.plist``.

        Returns
        -------
        str | None
            A sentence with the last macOS release that used the entry, or ``None`` if the entry is
            not known to be obsolete on the running release.
        """
        name = _OBSOLETE_SUFFIX_RE.sub('', _BUNDLE_PREFIX_RE.sub('', path.name).lower())
        for pattern, last in _OBSOLETE_APPLE_ENTRIES.items():
            if self.release[:len(last)] > last and fnmatchcase(name, pattern):
                return (f'macOS {".".join(map(str, last))} was the last release to use the entry. '
                        f'This system runs macOS {".".join(map(str, self.release))}.')
        return None

    @override
    def search_dirs(self) -> SearchDirs:
        """
        Get the XDG search directories and the macOS, Homebrew, MacPorts, and Xcode directories.

        Returns
        -------
        SearchDirs
            Directories to list.
        """
        dirs = super().search_dirs()
        return SearchDirs(
            files=(*dirs.files, *self.application_dirs(), Path('/Library/Application Support'),
                   Path('/Library/Frameworks'), Path('/Library/LaunchAgents'),
                   Path('/Library/LaunchDaemons'), Path('/Library/PreferencePanes'),
                   Path('/Library/PrivilegedHelperTools'), Path('/System/Library/Frameworks'),
                   Path('/System/Library/PrivateFrameworks'), self.home / 'Library' / 'Frameworks',
                   self.home / 'Library' / 'PreferencePanes',
                   *(p / d for p in _PREFIXES for d in ('etc', 'lib', 'libexec'))),
            programs=(*dirs.programs, Path('/Applications/Xcode.app/Contents/Developer/usr/bin'),
                      Path('/Library/Developer/CommandLineTools/usr/bin'),
                      Path('/opt/homebrew/Caskroom'), Path('/opt/homebrew/Cellar'),
                      Path('/opt/local/var/macports/software'), Path('/usr/local/Caskroom'),
                      Path('/usr/local/Cellar')))
