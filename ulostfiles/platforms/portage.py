"""Gentoo Portage installed package database."""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING
import contextlib
import re

from typing_extensions import override

from .base import PackageDatabase

if TYPE_CHECKING:
    from collections.abc import Iterator

__all__ = ('PortageDatabase',)

_DEFAULT_ROOT = Path('/var/db/pkg')
_VERSION_RE = re.compile(r'-\d+(?:\.\d+)*[a-z]?(?:_(?:alpha|beta|pre|rc|p)\d*)*(?:-r\d+)?$')


class PortageDatabase(PackageDatabase):
    """
    Portage installed package database.

    Parameters
    ----------
    root : Path
        Database directory with ``category/package-version`` subdirectories.
    """
    def __init__(self, root: Path = _DEFAULT_ROOT) -> None:
        self.root = root

    @override
    def is_available(self) -> bool:
        return self.root.is_dir()

    @override
    def iter_files(self) -> Iterator[str]:
        """
        Iterate paths recorded in every package's ``CONTENTS`` file.

        Yields
        ------
        str
            Path of a ``dir``, ``obj``, or ``sym`` entry.
        """
        for package in self.root.glob('*/*'):
            with contextlib.suppress(OSError):
                for line in (package / 'CONTENTS').read_text(encoding='utf-8',
                                                             errors='replace').splitlines():
                    match line[:4]:
                        case 'dir ':
                            yield line[4:]
                        case 'obj ':
                            yield line[4:].rsplit(' ', 2)[0]
                        case 'sym ':
                            yield line[4:].split(' -> ', 1)[0]

    @override
    def iter_programs(self) -> Iterator[str]:
        for package in self.root.glob('*/*'):
            yield _VERSION_RE.sub('', package.name)
