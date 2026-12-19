"""Find entries in the home directory that are unlikely to be used any more."""
from __future__ import annotations

from fnmatch import fnmatch
from pathlib import Path, PurePath
from types import MappingProxyType
from typing import TYPE_CHECKING, NamedTuple, cast
import contextlib
import logging
import os
import re
import string
import tomllib

import tomlkit

from .platforms import LinuxPlatform, MacOSPlatform, PortageDatabase, XDGPlatform

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping
    from datetime import datetime

    from tomlkit import TOMLDocument

    from .platforms import PackageDatabase, Platform
    from .typing import Config, Reason

__all__ = ('DEFAULT_ALIASES', 'PACKAGE_DATABASES', 'PLATFORMS', 'InstalledNames', 'LostFile',
           'UnsupportedPlatform', 'find_lost_files', 'get_installed_names', 'get_package_databases',
           'get_platform', 'is_stale', 'load_config', 'load_config_document', 'match_keys',
           'save_config', 'simplify_pattern')

log = logging.getLogger(__name__)

DEFAULT_ALIASES: dict[str, tuple[str, ...]] = {
    'megarc': ('megatools',),
    'net': ('dotnet',),
    'nuget': ('dotnet-sdk',),
    'pgpass': ('postgresql',),
    'powershell': ('pwsh',),
    'pypoetry': ('poetry',),
    'qrenderdoc*': ('renderdoc',),
    'qtproject*': ('qtbase', 'qtcore'),
    'zcompdump*': ('zsh',),
}
"""
Map of glob patterns to programs that use matching entries where the names do not match.

Patterns are matched against the lower-case entry name without a leading dot.
The aliases apply on every platform and are combined with
:py:attr:`~ulostfiles.platforms.base.Platform.aliases`.

:meta hide-value:
"""
PACKAGE_DATABASES: tuple[type[PackageDatabase], ...] = (PortageDatabase,)
"""
Package database classes. Each is constructed with defaults and used if available.

:meta hide-value:
"""
PLATFORMS: tuple[type[Platform], ...] = (LinuxPlatform, MacOSPlatform, XDGPlatform)
"""
Platform classes in order of preference.

:meta hide-value:
"""
_GENERIC_KEYS = frozenset({
    'app', 'bin', 'com', 'config', 'data', 'dev', 'doc', 'etc', 'include', 'index', 'info', 'io',
    'lib', 'lib32', 'lib64', 'libexec', 'license', 'local', 'man', 'misc', 'net', 'org', 'readme',
    'sbin', 'share', 'src', 'test', 'tests', 'usr', 'var'
})
_KDE_SUFFIX_RE = re.compile(r'(?:\.notifyrc|staterc|rc)$')
_LIB_PREFIX_MIN_LENGTH = 6
_MACOS_PREFIX_RE = re.compile(r'^(?:[0-9A-Z]{10}\.)?(?:groups?\.)?')
_MACOS_SUFFIX_RE = re.compile(r'\.(?:binarycookies|plist|savedstate)$')
_MIN_PREFIX = 3
_REVERSE_DNS_MIN_DOTS = 2
_REVERSE_DNS_ROOTS = frozenset({
    'app', 'ch', 'co', 'com', 'de', 'dev', 'eu', 'fr', 'io', 'jp', 'me', 'net', 'nl', 'org', 'ru',
    'sh', 'uk', 'us'
})
_SPLIT_RE = re.compile(r'[^a-z0-9]+')


class UnsupportedPlatform(Exception):
    """Raised when no platform class supports the running system."""


class InstalledNames(NamedTuple):
    """Match keys of installed software."""

    files: Mapping[str, str]
    """
    Map of keys of installed programs, packages, files, and directories to their source.

    These match exactly. The source is a path or a package name and is used in log messages.
    """
    programs: Mapping[str, str]
    """
    Map of lower-case names of installed programs and packages to their source.

    Names are included with and without trailing digits. These may match the start of a name.
    """
    domains: Mapping[str, str] = MappingProxyType({})
    """
    Map of vendor domains of installed applications to their source.

    An entry whose :py:meth:`~ulostfiles.platforms.Platform.domain` is a key belongs to an
    installed application.
    """


class LostFile(NamedTuple):
    """An entry that is likely unused."""

    path: Path
    """Path to the entry."""
    reason: Reason
    """Reason the entry is reported."""
    detail: str
    """Sentence explaining the reason, such as the installed name that matched."""


def match_keys(name: str) -> set[str]:
    """
    Get the keys used to match a file name against installed program names.

    Parameters
    ----------
    name : str
        File name such as ``.bash_history`` or ``org.mozilla.firefox``.

    Returns
    -------
    set[str]
        Lower-case keys: the name without a leading dot and the name without a KDE ``rc`` or
        ``staterc`` suffix. A reverse-DNS name adds its last token and every prefix of three or
        more components. Any other name adds its first token and the first token without trailing
        digits or a ``lib`` prefix. A macOS team identifier or ``group.`` or ``groups.`` prefix and
        a ``.binarycookies``, ``.plist``, or ``.savedState`` suffix are removed before the other
        keys are derived.
    """
    keys = {name.lower().lstrip('.')}
    name = _MACOS_SUFFIX_RE.sub('', _MACOS_PREFIX_RE.sub('', name).lower().lstrip('.'))
    keys.update((name, _KDE_SUFFIX_RE.sub('', name)))
    match [t for t in _SPLIT_RE.split(name) if t]:
        case [first, *_, last] if (first in _REVERSE_DNS_ROOTS
                                   and name.count('.') >= _REVERSE_DNS_MIN_DOTS):
            components = name.split('.')
            keys.update((last, *('.'.join(components[:i])
                                 for i in range(_REVERSE_DNS_MIN_DOTS + 1, len(components)))))
        case [first, *_]:
            keys.update((first, first.rstrip(string.digits)))
            if first.startswith('lib') and len(first) > _LIB_PREFIX_MIN_LENGTH:
                keys.add(first[3:])
    return {k for k in keys if len(k) > 1 and k not in _GENERIC_KEYS}


def get_platform(home: Path, environ: Mapping[str, str] = os.environ) -> Platform:
    """
    Get the platform of the running system.

    Parameters
    ----------
    home : Path
        Home directory.
    environ : Mapping[str, str]
        Environment variables.

    Returns
    -------
    Platform
        The first class in :py:data:`PLATFORMS` that supports the running system.

    Raises
    ------
    UnsupportedPlatform
        If no platform class supports the running system.
    """
    for cls in PLATFORMS:
        if cls.is_supported():
            return cls(home, environ)
    raise UnsupportedPlatform


def get_package_databases() -> tuple[PackageDatabase, ...]:
    """
    Get the package databases available on the running system.

    Returns
    -------
    tuple[PackageDatabase, ...]
        Instances of classes in :py:data:`PACKAGE_DATABASES` that are available.
    """
    return tuple(db for cls in PACKAGE_DATABASES if (db := cls()).is_available())


def _list_names(dirs: Iterable[Path]) -> Iterator[tuple[str, str]]:
    for directory in dirs:
        with contextlib.suppress(OSError):
            yield from ((entry.name, str(entry)) for entry in directory.iterdir())


def get_installed_names(platform: Platform, databases: Iterable[PackageDatabase]) -> InstalledNames:
    """
    Get match keys of installed programs and their files.

    Parameters
    ----------
    platform : Platform
        Platform providing the directories to list, the names of installed paths, and the display
        names of installed applications. Display names are added in lower case with and without
        spaces and only match exactly.
    databases : Iterable[PackageDatabase]
        Package databases. Package names are programs. Installed paths are files when
        :py:meth:`~ulostfiles.platforms.Platform.installed_name` returns a name.

    Returns
    -------
    InstalledNames
        Keys as produced by :py:func:`match_keys` and domains from
        :py:meth:`~ulostfiles.platforms.Platform.iter_domains`.
    """
    dirs = platform.search_dirs()
    databases = tuple(databases)
    programs = dict(_list_names(dirs.programs))
    programs.update(
        (n, f'package {n} ({type(db).__name__})') for db in databases for n in db.iter_programs())
    files = dict(_list_names(dirs.files))
    files.update((n, path) for db in databases for path in db.iter_files()
                 if (n := platform.installed_name(path)))
    applications = {
        key: source
        for name, source in platform.iter_application_names()
        for key in (name.lower(), name.lower().replace(' ', ''))
    }
    domains = dict(platform.iter_domains())
    log.debug('Collected %d program names, %d file names, %d application names, and %d domains.',
              len(programs), len(files), len(applications), len(domains))
    return InstalledNames(domains=domains,
                          files={
                              **{
                                  k: source
                                  for name, source in (*files.items(), *programs.items())
                                  for k in match_keys(name)
                              },
                              **applications
                          },
                          programs={
                              n: source
                              for name, source in programs.items()
                              for n in (name.lower(), name.lower().rstrip(string.digits))
                          })


def _find_owner(path: Path, names: InstalledNames, aliases: Mapping[str, Iterable[str]],
                domain: str | None) -> str | None:
    if domain is not None and (source := names.domains.get(domain)):
        return f'domain `{domain}` belongs to `{source}`'
    name = path.name.lower().lstrip('.')
    for pattern, programs in aliases.items():
        if fnmatch(name, pattern):
            for program in programs:
                for k in match_keys(program):
                    if k in names.files:
                        return (f'alias pattern `{pattern}` for `{program}` matches installed name'
                                f' `{k}` from `{names.files[k]}`')
    keys = match_keys(path.name)
    for key in sorted(keys):
        if key in names.files:
            return f'key `{key}` matches an installed name from `{names.files[key]}`'
    # ponytail: prefix match treats `.gitkraken` as owned when `git` is installed. Results err
    # towards not reporting. Use an ignore pattern if this hides real orphans.
    for key in sorted(keys):
        for i in range(_MIN_PREFIX, len(key)):
            if key[:i] in names.programs:
                return (f'key `{key}` starts with installed program `{key[:i]}` from '
                        f'`{names.programs[key[:i]]}`')
    return None


def _find_recent(path: Path, cutoff: float) -> Path | None:
    try:
        st = path.lstat()
    except OSError:
        return path
    if path.is_symlink():
        return path if st.st_mtime >= cutoff else None
    if not path.is_dir():
        return path if max(st.st_atime, st.st_mtime) >= cutoff else None
    if st.st_mtime >= cutoff:
        return path
    for root, dirs, files in os.walk(path):
        root_path = Path(root)
        for name in files:
            with contextlib.suppress(OSError):
                if max((f := (root_path / name).lstat()).st_atime, f.st_mtime) >= cutoff:
                    return root_path / name
        for name in dirs:
            with contextlib.suppress(OSError):
                if (root_path / name).lstat().st_mtime >= cutoff:
                    return root_path / name
    return None


def is_stale(path: Path, cutoff: float) -> bool:
    """
    Check if an entry was neither accessed nor modified since a time.

    Directory access times are ignored because listing a directory (including this scan) updates
    them.

    Parameters
    ----------
    path : Path
        File or directory. Symbolic links are not followed. The access time of a symbolic link is
        ignored because reading the link updates it.
    cutoff : float
        Time in seconds since the epoch.

    Returns
    -------
    bool
        ``True`` if every file time and directory modification time is older than ``cutoff``.
    """
    return _find_recent(path, cutoff) is None


def load_config_document(path: Path) -> TOMLDocument:
    """
    Load the user configuration file for editing, preserving comments and formatting.

    Parameters
    ----------
    path : Path
        TOML file. A missing file is treated as empty.

    Returns
    -------
    TOMLDocument
        Document to modify and pass to :py:func:`save_config`.
    """
    try:
        return tomlkit.parse(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return tomlkit.document()


def save_config(path: Path, doc: TOMLDocument) -> None:
    """
    Write the user configuration file, creating its parent directories.

    Parameters
    ----------
    path : Path
        TOML file.
    doc : TOMLDocument
        Document from :py:func:`load_config_document`.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(tomlkit.dumps(doc), encoding='utf-8')


def load_config(path: Path) -> Config:
    """
    Load the user configuration file.

    Parameters
    ----------
    path : Path
        TOML file. A missing file is treated as empty.

    Returns
    -------
    Config
        Parsed configuration.
    """
    try:
        return cast('Config', tomllib.loads(path.read_text(encoding='utf-8')))
    except FileNotFoundError:
        return {}


def _report(path: Path, reason: Reason, detail: str) -> LostFile:
    log.debug('Reporting `%s`. %s', path, detail)
    return LostFile(path, reason, detail)


def simplify_pattern(pattern: str, home: Path) -> str:
    """
    Get the simplest equivalent form of an ignore pattern.

    Patterns under the home directory become relative to it. Redundant separators, ``.``
    components, and trailing slashes are removed.

    Parameters
    ----------
    pattern : str
        Glob pattern such as ``~/dev*``, ``/home/user/.cache/ruff/``, or ``./.cache//ruff``.
    home : Path
        Home directory.

    Returns
    -------
    str
        Simplified pattern such as ``dev*`` or ``.cache/ruff``.
    """
    if pattern == '~' or pattern.startswith('~/'):
        pattern = f'{home.as_posix()}{pattern[1:]}'
    path = PurePath(pattern)
    return (path.relative_to(home) if path.is_relative_to(home) else path).as_posix()


def find_lost_files(platform: Platform,
                    names: InstalledNames,
                    *,
                    aliases: Mapping[str, Iterable[str]] | None = None,
                    ignore: Iterable[str] = (),
                    cutoff: datetime | None = None,
                    default_ignore: bool = True) -> Iterator[LostFile]:
    """
    Find entries in the home directory that are likely unused.

    Parameters
    ----------
    platform : Platform
        Platform providing the candidates.
    names : InstalledNames
        Installed name keys from :py:func:`get_installed_names`.
    aliases : Mapping[str, Iterable[str]] | None
        Map of glob patterns to program names that use matching entries. Defaults to
        :py:data:`DEFAULT_ALIASES` combined with
        :py:attr:`~ulostfiles.platforms.base.Platform.aliases`.
    ignore : Iterable[str]
        Glob patterns of paths to skip. A pattern starting with ``~/`` or an absolute pattern
        matches the absolute path, with ``~`` standing for the home directory. Other patterns match
        the path relative to the home directory.
    cutoff : datetime | None
        Report an entry of an installed program when it was neither accessed nor modified since
        this time. ``None`` disables the check.
    default_ignore : bool
        Skip entries the platform defines, such as ``~/.profile`` and Documents. When ``False``,
        only ``ignore`` patterns are skipped.

    Yields
    ------
    LostFile
        Entry and the reason it is reported.
    """
    home = platform.home
    if aliases is None:
        aliases = {**DEFAULT_ALIASES, **platform.aliases}
    aliases = {k.lower(): v for k, v in aliases.items()}
    ignore = tuple(f'{home.as_posix()}{p[1:]}' if p.startswith('~/') else p for p in ignore)
    if cutoff is not None:
        cutoff_text = cutoff.isoformat(sep=' ', timespec='minutes')
        log.debug('Stale cutoff is %s.', cutoff_text)
    for path in platform.iter_candidates(default_ignore=default_ignore):
        relative = (path.relative_to(home) if path.is_relative_to(home) else path).as_posix()
        if pattern := next(
            (p for p in ignore
             if fnmatch(path.as_posix() if PurePath(p).is_absolute() else relative, p)), None):
            log.debug('Ignoring `%s`. It matches ignore pattern `%s`.', path, pattern)
        elif path.is_symlink() and not path.exists():
            yield _report(path, 'broken-link', f'Symbolic link to missing `{path.readlink()}`.')
        elif program := platform.missing_program(path):
            yield _report(path, 'missing-program', f'Runs missing program `{program}`.')
        elif detail := platform.obsolete(path):
            yield _report(path, 'obsolete', detail)
        elif (owner := _find_owner(path, names, aliases, platform.domain(path))) is None:
            keys = ', '.join(f'`{k}`' for k in sorted(match_keys(path.name))) or '(none)'
            yield _report(path, 'not-installed', f'No installed name matches keys {keys}.')
        elif cutoff is None:
            log.debug('Skipping `%s`. Its %s.', path, owner)
        elif (recent := _find_recent(path, cutoff.timestamp())) is None:
            yield _report(
                path, 'stale', f'{owner[0].upper()}{owner[1:]}, but nothing in it was accessed or '
                f'modified since {cutoff_text}.')
        else:
            log.debug('Skipping `%s`. Its %s, and `%s` was accessed or modified after the cutoff.',
                      path, owner, recent)
