from __future__ import annotations

from pathlib import Path

from typing_extensions import override
import pytest

from ulostfiles.platforms import (
    LinuxPlatform,
    Platform,
    PortageDatabase,
    SearchDirs,
    XDGPlatform,
)
from ulostfiles.utils import InstalledNames, find_lost_files


def test_portage_database(tmp_path: Path) -> None:
    db = PortageDatabase(tmp_path / 'pkg')
    assert not db.is_available()
    package = tmp_path / 'pkg' / 'media-fonts' / 'font-adobe-75dpi-1.0.4-r1'
    package.mkdir(parents=True)
    (package / 'CONTENTS').write_text('dir /usr/share/kwallet\n'
                                      'obj /usr/share/config.kcfg/kwalletrc.kcfg abc 123\n'
                                      'sym /usr/bin/my prog -> prog 123\n'
                                      'garbage\n')
    (tmp_path / 'pkg' / 'x' / 'no-contents-2_rc1').mkdir(parents=True)
    assert db.is_available()
    assert sorted(db.iter_programs()) == ['font-adobe-75dpi', 'no-contents']
    assert list(db.iter_files()) == [
        '/usr/share/kwallet', '/usr/share/config.kcfg/kwalletrc.kcfg', '/usr/bin/my prog'
    ]


@pytest.mark.parametrize(('path', 'expected'), [
    ('/usr/bin/vim', 'vim'),
    ('/bin/sh', 'sh'),
    ('/usr/local/sbin/foo', 'foo'),
    ('/usr/share/cemu', 'cemu'),
    ('/usr/lib64/firefox', 'firefox'),
    ('/usr/lib/python3.14/site-packages/keras', 'keras'),
    ('/usr/share/config.kcfg/kwalletrc.kcfg', 'kwalletrc.kcfg'),
    ('/usr/share/locale/de/LC_MESSAGES/kmines.mo', 'kmines.mo'),
    ('/etc/firejail', 'firejail'),
    ('/etc/xdg/kdeglobals', 'kdeglobals'),
    ('/opt/pwsh-bin-7.6', 'pwsh-bin-7.6'),
    ('/etc/firejail/steam.profile', None),
    ('/usr/share/icons/hicolor/steam.svg', None),
    ('/usr/lib/python3.14/site-packages/einops/layers/keras.py', None),
    ('/opt/vscode/resources/app/adobe', None),
    ('/usr/include/stdio.h', None),
])
def test_linux_installed_name(home: Path, path: str, expected: str | None) -> None:
    assert LinuxPlatform(home, {}).installed_name(path) == expected


def test_linux_search_dirs(home: Path) -> None:
    dirs = LinuxPlatform(home, {'PATH': '/a:/b', 'XDG_DATA_DIRS': '/d'}).search_dirs()
    assert dirs.files[:2] == (Path('/etc/xdg'), Path('/d'))
    assert dirs.programs[:3] == (Path('/a'), Path('/b'), Path('/var/lib/flatpak/app'))
    assert dirs.programs[-1] == home / '.local/share/flatpak/app'


def test_linux_iter_candidates(home: Path) -> None:
    for rel in ('.foo', 'visible', 'Downloads', 'Videos', 'Renamed', '.profile', '.config/bar',
                '.config/autostart', '.local/share/baz', '.local/share/icons', '.var/app/org.x.Y'):
        (home / rel).mkdir(parents=True)
    (home / '.config/user-dirs.dirs').write_text('XDG_DOWNLOAD_DIR="$HOME/Renamed"\n')
    assert [p.relative_to(home).as_posix() for p in LinuxPlatform(home, {}).iter_candidates()] == [
        '.config/bar', '.local/share/baz', '.var/app/org.x.Y', '.foo', 'Downloads', 'visible'
    ]


def test_linux_iter_candidates_no_default_ignore(home: Path) -> None:
    for rel in ('.foo', 'Videos', '.profile', '.config/autostart', '.local/share/icons',
                '.local/state/x', '.var/app/org.x.Y', '.cache/thumbnails'):
        (home / rel).mkdir(parents=True)
    assert [
        p.relative_to(home).as_posix()
        for p in LinuxPlatform(home, {}).iter_candidates(default_ignore=False)
    ] == [
        '.cache/thumbnails', '.config/autostart', '.local/share/icons', '.var/app/org.x.Y', '.foo',
        '.profile', 'Videos', '.local/state/x'
    ]


def test_linux_has_atime(home: Path) -> None:
    platform = LinuxPlatform(home, {})
    platform.mounts = home / 'mounts'
    assert platform.has_atime(home)
    platform.mounts.write_text('/dev/a / ext4 rw,relatime 0 0\nshort\n'
                               f'auto {home} autofs rw,relatime 0 0\n'
                               f'/dev/b {home} ext4 rw,noatime 0 0\n')
    assert not platform.has_atime(home)
    assert platform.has_atime(Path('/'))


def test_linux_is_supported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('sys.platform', 'linux')
    assert LinuxPlatform.is_supported()
    monkeypatch.setattr('sys.platform', 'darwin')
    assert not LinuxPlatform.is_supported()


def test_xdg_is_not_supported_directly() -> None:
    assert not XDGPlatform.is_supported()


class _MinimalPlatform(Platform):
    @override
    def candidate_dirs(self) -> dict[str, Path]:
        return {'home': self.home}

    @override
    def installed_name(self, path: str) -> str | None:
        return None

    @classmethod
    @override
    def is_supported(cls) -> bool:
        return True

    @override
    def search_dirs(self) -> SearchDirs:
        return SearchDirs(files=(), programs=())


def test_platform_defaults(home: Path) -> None:
    (home / '.foo').mkdir()
    platform = _MinimalPlatform(home, {})
    assert platform.excluded_paths() == frozenset()
    assert platform.has_atime(home)
    assert list(platform.iter_candidates()) == [home / '.foo']
    assert list(platform.iter_application_names()) == []
    assert platform.aliases == {}


def test_platform_without_linux_aliases(home: Path) -> None:
    for name in ('.mozilla', '.nuget'):
        (home / name).mkdir()
    names = InstalledNames(files={
        'firefox': '/bin/firefox',
        'dotnet-sdk': '/bin/dotnet'
    },
                           programs={})
    assert [p.name for p, *_ in find_lost_files(_MinimalPlatform(home, {}), names)] == ['.mozilla']


def test_xdg_iter_application_names(home: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    data = tmp_path_factory.mktemp('share')
    (apps := data / 'applications').mkdir()
    (apps / 'sh.tat.tnfoview.desktop').write_text('[Desktop Entry]\n'
                                                  'GenericName=NFO viewer\n'
                                                  'Name[de]=Betrachter\n'
                                                  'Name = Tatsh NFO Viewer\n'
                                                  'StartupWMClass=sh.tat.tnfoview\n'
                                                  '[Desktop Action new]\n'
                                                  'Name=New Window\n')
    (apps / 'broken.desktop').mkdir()
    (user_apps := home / '.local/share/applications').mkdir(parents=True)
    (user_apps / 'mine.desktop').write_text('[Desktop Entry]\nName=Mine\n')
    assert list(LinuxPlatform(home, {
        'XDG_DATA_DIRS': str(data)
    }).iter_application_names()) == [
        ('Tatsh NFO Viewer', str(apps / 'sh.tat.tnfoview.desktop')),
        ('sh.tat.tnfoview', str(apps / 'sh.tat.tnfoview.desktop')),
        ('Mine', str(user_apps / 'mine.desktop')),
    ]
