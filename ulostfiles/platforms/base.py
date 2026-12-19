"""Interfaces for operating systems and package managers."""
from __future__ import annotations

from abc import ABC, abstractmethod
from fnmatch import fnmatch
from typing import TYPE_CHECKING, ClassVar, NamedTuple
import contextlib

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping
    from pathlib import Path

__all__ = ('PackageDatabase', 'Platform', 'SearchDirs')


class SearchDirs(NamedTuple):
    """Directories whose entries identify installed software."""

    files: tuple[Path, ...]
    """Directories of installed files such as ``/usr/share``. Entries match exactly."""
    programs: tuple[Path, ...]
    """Directories of programs such as the ``PATH`` entries. Entries may match a prefix."""


class Platform(ABC):
    """
    Operating system conventions for application data and installed software.

    Parameters
    ----------
    home : Path
        Home directory.
    environ : Mapping[str, str]
        Environment variables.
    """

    aliases: ClassVar[Mapping[str, tuple[str, ...]]] = {}
    """Map of glob patterns to program names for platform-specific entries."""
    standard_entries: ClassVar[Mapping[str, tuple[str, ...]]] = {}
    """
    Map of candidate directory kinds to glob patterns of entries defined by the platform.

    Matching entries are never candidates.
    """
    def __init__(self, home: Path, environ: Mapping[str, str]) -> None:
        self.environ = environ
        self.home = home

    @abstractmethod
    def candidate_dirs(self) -> dict[str, Path]:
        """
        Get the directories whose entries are candidates, keyed by kind.

        The kind selects patterns from :py:attr:`standard_entries`.

        Returns
        -------
        dict[str, Path]
            Map of kinds to directories.
        """

    # ruff: ignore[unused-self, unused-method-parameter]
    def domain(self, path: Path) -> str | None:
        """
        Get the vendor domain that identifies the owner of an entry.

        An entry with a domain belongs to an installed application when
        :py:meth:`iter_domains` yields the domain.

        Parameters
        ----------
        path : Path
            Candidate entry.

        Returns
        -------
        str | None
            The domain, or ``None`` if the entry is not named after one.
        """
        return None

    def excluded_paths(self) -> frozenset[Path]:  # ruff: ignore[unused-self]
        """
        Get paths that are never candidates, such as the user's documents directory.

        Returns
        -------
        frozenset[Path]
            Excluded paths.
        """
        return frozenset()

    def has_atime(self, path: Path) -> bool:  # ruff: ignore[unused-self, unused-method-parameter]
        """
        Check if the file system of a path records access times.

        Parameters
        ----------
        path : Path
            Path on the file system.

        Returns
        -------
        bool
            ``True`` unless access times are known to be disabled.
        """
        return True

    def iter_application_names(self) -> Iterator[tuple[str, str]]:  # ruff: ignore[unused-self]
        """
        Iterate display names of installed applications.

        Applications commonly name configuration files after their display name, such as
        ``~/.config/Tatsh NFO Viewerrc``. A display name only matches a whole entry name.

        Yields
        ------
        tuple[str, str]
            Display name and its source, such as a file path.
        """
        yield from ()

    def iter_domains(self) -> Iterator[tuple[str, str]]:  # ruff: ignore[unused-self]
        """
        Iterate the vendor domains of installed applications.

        Yields
        ------
        tuple[str, str]
            Domain and its source, such as an application bundle path.
        """
        yield from ()

    @abstractmethod
    def installed_name(self, path: str) -> str | None:
        """
        Get the name that identifies an application from an installed file path.

        Parameters
        ----------
        path : str
            Absolute path recorded by a package manager.

        Returns
        -------
        str | None
            The name, or ``None`` if the path does not identify an application.
        """

    @classmethod
    @abstractmethod
    def is_supported(cls) -> bool:
        """
        Check if the running system uses this platform.

        Returns
        -------
        bool
            ``True`` if supported.
        """

    def iter_candidates(self, *, default_ignore: bool = True) -> Iterator[Path]:
        """
        Iterate entries that belong to an application.

        Parameters
        ----------
        default_ignore : bool
            Skip :py:attr:`standard_entries` and :py:meth:`excluded_paths`. Candidate
            directories and their parents are always skipped. A standard entry is a candidate when
            :py:meth:`obsolete` returns a reason.

        Yields
        ------
        Path
            Candidate entry.
        """
        dirs = self.candidate_dirs()
        skip = {*dirs.values(), *(p for d in dirs.values() for p in d.parents)}
        if default_ignore:
            skip.update(self.excluded_paths())
        for kind, directory in dirs.items():
            patterns = self.standard_entries.get(kind, ()) if default_ignore else ()
            with contextlib.suppress(OSError):
                for entry in sorted(directory.iterdir()):
                    if entry not in skip and (not any(fnmatch(entry.name, p)
                                                      for p in patterns) or self.obsolete(entry)):
                        yield entry

    # ruff: ignore[unused-self, unused-method-parameter]
    def missing_program(self, path: Path) -> str | None:
        """
        Get the program that an entry such as a login item runs if the program does not exist.

        Parameters
        ----------
        path : Path
            Candidate entry.

        Returns
        -------
        str | None
            The missing program, or ``None`` if the entry does not run a program or the program
            exists.
        """
        return None

    # ruff: ignore[unused-self, unused-method-parameter]
    def obsolete(self, path: Path) -> str | None:
        """
        Get why an entry of a removed system component is obsolete.

        Parameters
        ----------
        path : Path
            Candidate entry.

        Returns
        -------
        str | None
            A sentence explaining the reason, or ``None`` if the entry is not obsolete.
        """
        return None

    @abstractmethod
    def search_dirs(self) -> SearchDirs:
        """
        Get the directories whose entries identify installed software.

        Returns
        -------
        SearchDirs
            Directories to list.
        """


class PackageDatabase(ABC):
    """A package manager's record of installed packages."""
    @abstractmethod
    def is_available(self) -> bool:
        """
        Check if the database exists on the running system.

        Returns
        -------
        bool
            ``True`` if available.
        """

    @abstractmethod
    def iter_files(self) -> Iterator[str]:
        """
        Iterate absolute paths of installed files and directories.

        Yields
        ------
        str
            Path.
        """

    @abstractmethod
    def iter_programs(self) -> Iterator[str]:
        """
        Iterate installed package names without versions.

        Yields
        ------
        str
            Package name.
        """
