from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING
import plistlib
import sys

from typing_extensions import override
import pytest

from ulostfiles.platforms import (
    LinuxPlatform,
    MacOSPlatform,
    Platform,
    PortageDatabase,
    SearchDirs,
    XDGPlatform,
)
from ulostfiles.utils import InstalledNames, find_lost_files

if TYPE_CHECKING:
    from collections.abc import Mapping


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


@pytest.mark.skipif(sys.platform != 'linux', reason='Only Linux reads user-dirs.dirs.')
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


def test_xdg_is_supported() -> None:
    assert XDGPlatform.is_supported()


def test_xdg_home(home: Path) -> None:
    dirs = XDGPlatform(home, {
        'XDG_CACHE_HOME': 'relative',
        'XDG_CONFIG_HOME': '/conf',
        'XDG_DATA_HOME': ''
    }).candidate_dirs()
    assert (dirs['cache'], dirs['config'], dirs['data'],
            dirs['state']) == (home / '.cache', Path('/conf'), home / '.local/share',
                               home / '.local/state')


def test_xdg_data_home_used_everywhere(home: Path,
                                       tmp_path_factory: pytest.TempPathFactory) -> None:
    data = tmp_path_factory.mktemp('data')
    (data / 'applications').mkdir()
    (data / 'applications/x.desktop').write_text('[Desktop Entry]\nName=X\n')
    platform = XDGPlatform(home, {
        'XDG_DATA_DIRS': str(home / 'nonexistent'),
        'XDG_DATA_HOME': str(data),
        'XDG_STATE_HOME': '/st'
    })
    assert platform.search_dirs().programs[-1] == data / 'flatpak/app'
    assert list(platform.iter_application_names()) == [('X', str(data / 'applications/x.desktop'))]
    assert platform.candidate_dirs()['state'] == Path('/st')


def test_macos_is_supported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('sys.platform', 'darwin')
    assert MacOSPlatform.is_supported()
    monkeypatch.setattr('sys.platform', 'linux')
    assert not MacOSPlatform.is_supported()


def test_macos_candidate_dirs_as_root() -> None:
    root_home = Path('/var/root')
    dirs = MacOSPlatform(root_home, {}).candidate_dirs()
    assert dirs['preferences'] == root_home / 'Library/Preferences'
    assert dirs['application-support'] == root_home / 'Library/Application Support'
    assert dirs['config'] == root_home / '.config'
    assert all(d.is_relative_to(root_home) for d in dirs.values())
    assert root_home / 'Movies' in MacOSPlatform(root_home, {}).excluded_paths()


def test_macos_iter_candidates(home: Path) -> None:
    for rel in ('.config/bar', '.CFUserTextEncoding', 'Applications', 'Movies', 'stuff',
                'Library/Application Support/Foo', 'Library/Application Support/AddressBook',
                'Library/Caches/TemporaryItems', 'Library/Caches/org.foo.Bar',
                'Library/Containers/com.apple.mail', 'Library/Containers/com.apple.Grab',
                'Library/Group Containers/6N38VWS5BX.group.com.apple.x',
                'Library/Preferences/ByHost', 'Library/Keychains'):
        (home / rel).mkdir(parents=True)
    for rel in ('Library/Preferences/com.apple.dock.plist', 'Library/Preferences/com.foo.plist',
                'Library/Preferences/.GlobalPreferences.plist',
                'Library/Preferences/com.apple.iTunes.plist'):
        (home / rel).touch()
    platform = MacOSPlatform(home, {})
    platform.release = ()
    assert [p.relative_to(home).as_posix() for p in platform.iter_candidates()] == [
        '.config/bar', 'stuff', 'Library/Application Support/Foo', 'Library/Caches/org.foo.Bar',
        'Library/Preferences/com.foo.plist'
    ]
    platform.release = (13, 6)
    assert [p.relative_to(home).as_posix() for p in platform.iter_candidates()] == [
        '.config/bar', 'stuff', 'Library/Application Support/Foo', 'Library/Caches/org.foo.Bar',
        'Library/Containers/com.apple.Grab', 'Library/Preferences/com.apple.iTunes.plist',
        'Library/Preferences/com.foo.plist'
    ]


@pytest.mark.parametrize(('name', 'release', 'expected'), [
    ('Preferences/com.apple.iTunes.plist', (10, 15), 'macOS 10.14'),
    ('Preferences/com.apple.iTunes.plist', (10, 14, 6), None),
    ('Preferences/com.apple.NetworkUtility.plist', (12,), 'macOS 11'),
    ('Preferences/com.apple.NetworkUtility.plist', (11, 7), None),
    ('Containers/com.apple.share.Twitter.post', (13, 6), 'macOS 10.13'),
    ('Cookies/com.apple.iTunes.binarycookies', (13,), 'macOS 10.14'),
    ('Saved Application State/com.apple.Grab.savedState', (13,), 'macOS 10.13'),
    ('Containers/com.apple.share.System.add-to-iphoto', (13,), None),
    ('Preferences/com.apple.QuickTimePlayerX.plist', (13,), None),
    ('Preferences/com.apple.iTunes.plist', (), None),
])
def test_macos_obsolete(home: Path, name: str, release: tuple[int, ...],
                        expected: str | None) -> None:
    platform = MacOSPlatform(home, {})
    platform.release = release
    detail = platform.obsolete(home / 'Library' / name)
    assert (detail and detail.split(' was the last release')[0]) == expected


def test_macos_release(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('platform.mac_ver', lambda: ('13.6.6', ('', '', ''), 'arm64'))
    assert MacOSPlatform(home, {}).release == (13, 6, 6)
    monkeypatch.setattr('platform.mac_ver', lambda: ('', ('', '', ''), ''))
    assert MacOSPlatform(home, {}).release == ()


@pytest.mark.parametrize(('name', 'expected'), [
    ('Preferences/com.example.App.plist', 'com.example'),
    ('Preferences/com.Example.App.helper.plist', 'com.example'),
    ('Containers/6N38VWS5BX.ru.keepcoder.Telegram', 'ru.keepcoder'),
    ('Containers/io.github.someone.Tool', 'io.github.someone'),
    ('Preferences/io.github.plist', None),
    ('Preferences/loginwindow.plist', None),
    ('Preferences/org.videolan.vlc', 'org.videolan'),
    ('Caches/com.example.App', None),
    ('Preferences/io.github.someone.Tool.plist', 'io.github.someone'),
    ('Preferences/6N38VWS5BX.com.Example.App.plist', 'com.example'),
    ('Group Containers/group.com.example.x', None),
    ('Preferences/Foo Bar.plist', None),
])
def test_macos_domain(home: Path, name: str, expected: str | None) -> None:
    assert MacOSPlatform(home, {}).domain(home / 'Library' / name) == expected


def _write_bundle(bundle: Path, info: Mapping[str, str] | list[str]) -> None:
    (bundle / 'Contents').mkdir(parents=True)
    (bundle / 'Contents' / 'Info.plist').write_bytes(plistlib.dumps(info))


def test_macos_iter_application_names(home: Path, tmp_path_factory: pytest.TempPathFactory,
                                      monkeypatch: pytest.MonkeyPatch) -> None:
    apps = tmp_path_factory.mktemp('Applications')
    _write_bundle(apps / 'Foo.app', {
        'CFBundleExecutable': 'foo',
        'CFBundleIdentifier': 'org.foo.Foo',
        'CFBundleName': ''
    })
    _write_bundle(apps / 'Foo.app/Contents/Library/LoginItems/Helper.app',
                  {'CFBundleIdentifier': 'org.foo.Helper'})
    _write_bundle(apps / 'Utilities/List.app', ['not', 'a', 'dict'])
    (apps / 'Utilities/Broken.app/Contents').mkdir(parents=True)
    (apps / 'Utilities/Broken.app/Contents/Info.plist').write_text('garbage')
    (apps / 'Utilities/NoInfo.app').mkdir()
    (lib := apps / 'Foo.app/Contents/Frameworks/Lib.framework/Resources').mkdir(parents=True)
    (lib / 'Info.plist').write_bytes(
        plistlib.dumps({
            'CFBundleIdentifier': 'org.cocoapods.Lib',
            'CFBundleName': 'Lib'
        }))
    _write_bundle(apps / 'A/B/Deep.app', {'CFBundleIdentifier': 'io.github.someone.Deep'})
    _write_bundle(apps / 'A/B/C/TooDeep.app', {'CFBundleIdentifier': 'org.deep.TooDeep'})
    _write_bundle(apps / 'Thing.framework/Inner.app', {'CFBundleIdentifier': 'org.thing.Inner'})
    (apps / 'Link').symlink_to(apps / 'A')
    (apps / 'readme.txt').touch()
    monkeypatch.setattr(MacOSPlatform, 'application_dirs', lambda _: (apps, apps / 'missing'))
    monkeypatch.setattr(MacOSPlatform, 'domain_dirs', lambda _: (apps,))
    platform = MacOSPlatform(home, {})
    assert [(name, Path(source).relative_to(apps).as_posix())
            for name, source in platform.iter_application_names()
            if Path(source).is_relative_to(apps)] == [
                ('Deep', 'A/B/Deep.app'),
                ('io.github.someone.Deep', 'A/B/Deep.app'),
                ('Foo', 'Foo.app'),
                ('foo', 'Foo.app'),
                ('org.foo.Foo', 'Foo.app'),
                ('org.foo.Helper', 'Foo.app/Contents/Library/LoginItems/Helper.app'),
                ('Broken', 'Utilities/Broken.app'),
                ('List', 'Utilities/List.app'),
                ('NoInfo', 'Utilities/NoInfo.app'),
            ]
    assert [(domain, Path(source).relative_to(apps).as_posix())
            for domain, source in platform.iter_domains()] == [
                ('io.github.someone', 'A/B/Deep.app'),
                ('org.foo', 'Foo.app'),
                ('org.foo', 'Foo.app/Contents/Library/LoginItems/Helper.app'),
            ]


_AGENTS: tuple[tuple[str, Mapping[str, object] | list[str]], ...] = (
    ('args', {
        'ProgramArguments': ['/missing/a', '-x']
    }),
    ('empty', {}),
    ('empty-args', {
        'ProgramArguments': []
    }),
    ('exists', {
        'Program': '/'
    }),
    ('list', ['x']),
    ('non-string-program', {
        'Program': 5,
        'ProgramArguments': ['/missing/d']
    }),
    ('program', {
        'Program': '/missing/b'
    }),
    ('program-first', {
        'Program': '/',
        'ProgramArguments': ['/missing/x']
    }),
    ('relative', {
        'Program': 'grive'
    }),
)


def test_macos_missing_program(home: Path) -> None:
    (agents := home / 'Library/LaunchAgents').mkdir(parents=True)
    platform = MacOSPlatform(home, {})
    for name, agent in _AGENTS:
        (agents / f'{name}.plist').write_bytes(plistlib.dumps(agent))
    (agents / 'broken.plist').write_text('garbage')
    (agents / 'dir.plist').mkdir()
    (agents / 'readme.txt').touch()
    (other := home / 'Library/Preferences').mkdir()
    (other / 'other.plist').write_bytes(plistlib.dumps({'Program': '/missing/c'}))
    assert {
        p.name: platform.missing_program(p)
        for p in (*agents.iterdir(), other / 'other.plist')
    } == {
        'args.plist': '/missing/a',
        'broken.plist': None,
        'dir.plist': None,
        'empty-args.plist': None,
        'empty.plist': None,
        'exists.plist': None,
        'list.plist': None,
        'non-string-program.plist': '/missing/d',
        'other.plist': None,
        'program-first.plist': None,
        'program.plist': '/missing/b',
        'readme.txt': None,
        'relative.plist': None
    }


_BAD_PLISTS = (
    b'<?xml version="1.0"?><plist><dict><key>a</key>',
    b'<?xml version="1.0"?><plist><dict><key>a</key><integer>x</integer></dict></plist>',
    b'<?xml version="1.0"?><plist><dict><string>a</string></dict></plist>',
)


@pytest.mark.parametrize('content', _BAD_PLISTS)
def test_macos_malformed_plists(home: Path, tmp_path_factory: pytest.TempPathFactory,
                                monkeypatch: pytest.MonkeyPatch, content: bytes) -> None:
    (agents := home / 'Library/LaunchAgents').mkdir(parents=True)
    (agents / 'bad.plist').write_bytes(content)
    apps = tmp_path_factory.mktemp('Applications')
    (apps / 'Bad.app/Contents').mkdir(parents=True)
    (apps / 'Bad.app/Contents/Info.plist').write_bytes(content)
    monkeypatch.setattr(MacOSPlatform, 'application_dirs', lambda _: (apps,))
    monkeypatch.setattr(MacOSPlatform, 'domain_dirs', lambda _: (apps,))
    platform = MacOSPlatform(home, {})
    assert platform.missing_program(agents / 'bad.plist') is None
    assert ('Bad', str(apps / 'Bad.app')) in list(platform.iter_application_names())
    assert list(platform.iter_domains()) == []


def test_macos_search_dirs(home: Path) -> None:
    platform = MacOSPlatform(home, {'PATH': '/a', 'XDG_DATA_DIRS': '/opt/local/share'})
    assert platform.data_dirs() == (Path('/opt/local/share'), Path('/opt/homebrew/share'),
                                    Path('/usr/local/share'))
    assert platform.domain_dirs() == (Path('/Applications'), home / 'Applications')
    dirs = platform.search_dirs()
    assert {Path('/Applications'),
            Path('/Library/Application Support'), home / 'Applications'} <= set(dirs.files)
    assert dirs.programs[0] == Path('/a')
    assert Path('/opt/local/var/macports/software') in dirs.programs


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
    assert list(platform.iter_domains()) == []
    assert platform.domain(home / '.foo') is None
    assert platform.missing_program(home / '.foo') is None
    assert platform.obsolete(home / '.foo') is None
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
