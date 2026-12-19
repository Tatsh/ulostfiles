from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING
import logging
import os
import plistlib
import time

import pytest

from ulostfiles.platforms import (
    LinuxPlatform,
    MacOSPlatform,
    PortageDatabase,
    SearchDirs,
    XDGPlatform,
)
from ulostfiles.utils import (
    InstalledNames,
    LostFile,
    UnsupportedPlatform,
    find_lost_files,
    get_installed_names,
    get_package_databases,
    get_platform,
    is_stale,
    load_config,
    match_keys,
    simplify_pattern,
)

if TYPE_CHECKING:
    from collections.abc import Iterable

    from pytest_mock import MockerFixture

OLD = time.time() - 1000 * 86400


def _make_old(path: Path) -> None:
    os.utime(path, (OLD, OLD))


def _names(files: Iterable[str] = (), programs: Iterable[str] = ()) -> InstalledNames:
    return InstalledNames(files={k: f'/src/{k}'
                                 for k in files},
                          programs={k: f'/src/{k}'
                                    for k in programs})


@pytest.mark.parametrize(('name', 'expected'), [
    ('.bash_history', {'bash_history', 'bash'}),
    ('.gtkrc-2.0', {'gtkrc-2.0', 'gtkrc'}),
    ('kreversirc', {'kreversirc', 'kreversi'}),
    ('kdirselectstaterc', {'kdirselectstaterc', 'kdirselect'}),
    ('kreversi.notifyrc', {'kreversi.notifyrc', 'kreversi'}),
    ('libkunitconversion', {'libkunitconversion', 'kunitconversion'}),
    ('python3.13', {'python3.13', 'python3', 'python'}),
    ('org.mozilla.firefox', {'org.mozilla.firefox', 'firefox'}),
    ('com.DanielStorm.Fanny.plist',
     {'com.danielstorm.fanny.plist', 'com.danielstorm.fanny', 'fanny'}),
    ('6N38VWS5BX.ru.keepcoder.Telegram.TelegramShare', {
        '6n38vws5bx.ru.keepcoder.telegram.telegramshare', 'ru.keepcoder.telegram.telegramshare',
        'ru.keepcoder.telegram', 'telegramshare'
    }),
    ('group.com.apple.notes', {'group.com.apple.notes', 'com.apple.notes', 'notes'}),
    ('sh.tat.Grive.plist', {'sh.tat.grive.plist', 'sh.tat.grive', 'grive'}),
    ('Foo.savedState', {'foo.savedstate', 'foo'}),
    ('lib', set()),
    ('src', set()),
    ('.-_', {'-_'}),
])
def test_match_keys(name: str, expected: set[str]) -> None:
    assert match_keys(name) == expected


@pytest.mark.parametrize(('pattern', 'expected'), [
    ('~/dev*', 'dev*'),
    ('/HOME/.cache/ruff/', '.cache/ruff'),
    ('./.cache//ruff', '.cache/ruff'),
    ('dev*', 'dev*'),
    ('~', '.'),
    ('~user/x', '~user/x'),
    ('/opt//x/', '/opt/x'),
    ('/HOMEx/y', '/HOMEx/y'),
])
def test_simplify_pattern(pattern: str, expected: str) -> None:
    assert simplify_pattern(pattern.replace('/HOME', '/home/u'),
                            Path('/home/u')) == expected.replace('/HOME', '/home/u')


def test_get_platform(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr('sys.platform', 'linux')
    assert isinstance(get_platform(home), LinuxPlatform)
    monkeypatch.setattr('sys.platform', 'darwin')
    assert isinstance(get_platform(home), MacOSPlatform)
    monkeypatch.setattr('sys.platform', 'haiku1')
    assert type(get_platform(home)) is XDGPlatform
    monkeypatch.setattr('ulostfiles.utils.PLATFORMS', ())
    with pytest.raises(UnsupportedPlatform):
        get_platform(home)


def test_get_package_databases(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(PortageDatabase, 'is_available', lambda _: True)
    assert [type(db) for db in get_package_databases()] == [PortageDatabase]
    monkeypatch.setattr(PortageDatabase, 'is_available', lambda _: False)
    assert get_package_databases() == ()


def test_get_installed_names(home: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    root = tmp_path_factory.mktemp('root')
    (bin_dir := root / 'bin').mkdir()
    (bin_dir / 'kwalletd6').touch()
    (share := root / 'share').mkdir()
    (share / 'kwin').mkdir()
    package = root / 'pkg' / 'dev-vcs' / 'gnu-efi-4.0'
    package.mkdir(parents=True)
    (package / 'CONTENTS').write_text('obj /usr/share/config.kcfg/kwalletrc.kcfg abc 123\n'
                                      'obj /etc/firejail/steam.profile abc 123\n')
    names = get_installed_names(
        LinuxPlatform(home, {
            'PATH': str(bin_dir),
            'XDG_CONFIG_DIRS': str(share),
            'XDG_DATA_DIRS': str(root / 'missing')
        }), (PortageDatabase(root / 'pkg'),))
    assert names.programs == {
        'kwalletd6': str(bin_dir / 'kwalletd6'),
        'kwalletd': str(bin_dir / 'kwalletd6'),
        'gnu-efi': 'package gnu-efi (PortageDatabase)'
    }
    assert {'kwin', 'kwalletrc', 'kwalletrc.kcfg', 'gnu', 'kwalletd'} <= names.files.keys()
    assert names.files['kwalletrc'] == '/usr/share/config.kcfg/kwalletrc.kcfg'
    assert 'steam' not in names.files


def test_is_stale(tmp_path: Path) -> None:
    cutoff = time.time() - 86400
    directory = tmp_path / 'd'
    (directory / 'sub').mkdir(parents=True)
    (file := directory / 'sub' / 'f').touch()
    assert not is_stale(directory, cutoff)
    for path in (file, directory / 'sub', directory):
        _make_old(path)
    assert is_stale(directory, cutoff)
    (directory / 'sub' / 'new').touch()
    _make_old(directory / 'sub')
    _make_old(directory)
    assert not is_stale(directory, cutoff)
    (directory / 'sub' / 'new').unlink()
    (directory / 'sub2').mkdir()
    _make_old(directory)
    assert not is_stale(directory, cutoff)
    assert not is_stale(tmp_path / 'missing', cutoff)
    _make_old(file)
    assert is_stale(file, cutoff)
    (link := tmp_path / 'link').symlink_to(file)
    assert not is_stale(link, cutoff)
    os.utime(link, (time.time(), OLD), follow_symlinks=False)
    assert is_stale(link, cutoff)


def test_load_config(tmp_path: Path) -> None:
    assert load_config(tmp_path / 'missing.toml') == {}
    (config := tmp_path / 'c.toml').write_text("ignore = ['.x']\n")
    assert load_config(config) == {'ignore': ['.x']}


def test_find_lost_files(home: Path) -> None:
    for rel in ('.vimrc', '.viminfo', '.mozilla', '.oldapp', '.ignored', '.bash_history',
                '.config/vim', '.kwin', '.steam', '.gnuradio'):
        (home / rel).mkdir(parents=True)
    (home / '.dangling').symlink_to(home / 'missing')
    _make_old(home / '.bash_history')
    names = _names(files=('bash', 'firefox', 'gnu', 'kwin', 'ste', 'vim'),
                   programs=('bash', 'firefox', 'gnu-efi', 'vim'))
    platform = LinuxPlatform(home, {})
    assert [(p.name, r) for p, r, _ in find_lost_files(
        platform, names, ignore=('.ignored',), cutoff=datetime.now(UTC) - timedelta(days=30))
            ] == [('.bash_history', 'stale'), ('.dangling', 'broken-link'),
                  ('.gnuradio', 'not-installed'), ('.oldapp', 'not-installed'),
                  ('.steam', 'not-installed')]
    assert [p.name for p, *_ in find_lost_files(platform, names, aliases={}, ignore=('.ignored',))
            ] == ['.dangling', '.gnuradio', '.mozilla', '.oldapp', '.steam']


def test_find_lost_files_missing_program(home: Path) -> None:
    (agents := home / 'Library' / 'LaunchAgents').mkdir(parents=True)
    (agents / 'sh.tat.grive.plist').write_bytes(
        plistlib.dumps({'ProgramArguments': [str(home / 'missing'), '-x']}))
    assert list(find_lost_files(MacOSPlatform(home, {}), _names(files=('grive',)))) == [
        LostFile(agents / 'sh.tat.grive.plist', 'missing-program',
                 f'Runs missing program `{home / "missing"}`.')
    ]


def test_find_lost_files_domains_and_obsolete(home: Path) -> None:
    (prefs := home / 'Library' / 'Preferences').mkdir(parents=True)
    for name in ('com.apple.iTunes.plist', 'org.quassel-irc.quasselclient.plist',
                 'com.yujitach.MenuMeters.plist'):
        (prefs / name).touch()
    platform = MacOSPlatform(home, {})
    platform.release = (13, 6)
    names = InstalledNames(domains={'org.quassel-irc': '/Applications/Quassel Client.app'},
                           files={},
                           programs={})
    assert [(p.name, r, d) for p, r, d in find_lost_files(platform, names)] == [
        ('com.apple.iTunes.plist', 'obsolete',
         'macOS 10.14 was the last release to use the entry. This system runs macOS 13.6.'),
        ('com.yujitach.MenuMeters.plist', 'not-installed',
         ('No installed name matches keys `com.yujitach.menumeters`, '
          '`com.yujitach.menumeters.plist`, `menumeters`.')),
    ]


def test_find_lost_files_domain_stale(home: Path) -> None:
    (prefs := home / 'Library' / 'Preferences').mkdir(parents=True)
    (plist := prefs / 'org.x.App.plist').touch()
    _make_old(plist)
    cutoff = datetime.now(UTC) - timedelta(days=30)
    names = InstalledNames(domains={'org.x': '/X.app'}, files={}, programs={})
    assert list(find_lost_files(MacOSPlatform(home, {}), names, cutoff=cutoff)) == [
        LostFile(plist, 'stale', ('Domain `org.x` belongs to `/X.app`, but nothing in it was '
                                  'accessed or modified since '
                                  f'{cutoff.isoformat(sep=" ", timespec="minutes")}.'))
    ]


def test_find_lost_files_ignore_before_macos_reasons(home: Path) -> None:
    (agents := home / 'Library' / 'LaunchAgents').mkdir(parents=True)
    (agents / 'a.plist').write_bytes(plistlib.dumps({'Program': '/missing/a'}))
    (prefs := home / 'Library' / 'Preferences').mkdir(parents=True)
    (prefs / 'com.apple.iTunes.plist').touch()
    platform = MacOSPlatform(home, {})
    platform.release = (13,)
    assert list(find_lost_files(platform, _names(), ignore=('Library/*',))) == []


def test_get_installed_names_domains(home: Path, mocker: MockerFixture) -> None:
    mocker.patch.object(MacOSPlatform, 'iter_domains', return_value=iter([('org.x', '/X.app')]))
    mocker.patch.object(MacOSPlatform, 'search_dirs', return_value=SearchDirs((), ()))
    mocker.patch.object(MacOSPlatform, 'iter_application_names', return_value=iter(()))
    assert get_installed_names(MacOSPlatform(home, {}), ()).domains == {'org.x': '/X.app'}


@pytest.mark.parametrize(('pattern', 'expected'), [
    ('~/dev*', ['.config/dev-tool', 'comfy']),
    ('dev*', ['.config/dev-tool', 'comfy']),
    ('/HOME/dev*', ['.config/dev-tool', 'comfy']),
    ('*dev*', ['comfy']),
    ('~/*dev*', ['comfy']),
])
def test_find_lost_files_ignore_globs(home: Path, pattern: str, expected: list[str]) -> None:
    for rel in ('dev', 'dev-done', 'dev-paused', 'devious', 'comfy', '.config/dev-tool'):
        (home / rel).mkdir(parents=True)
    names = _names()
    ignore = (pattern.replace('/HOME', str(home)),)
    assert [
        p.relative_to(home).as_posix()
        for p, *_ in find_lost_files(LinuxPlatform(home, {}), names, ignore=ignore)
    ] == expected


def test_find_lost_files_debug_log(home: Path, caplog: pytest.LogCaptureFixture) -> None:
    for rel in ('.mozilla', '.viminfo', '.vimrc', '.oldapp', '.ignored', '.bash_history'):
        (home / rel).mkdir()
    (home / '.vimrc' / 'f').touch()
    _make_old(home / '.bash_history')
    (home / '.dangling').symlink_to(home / 'missing')
    names = _names(files=('bash', 'firefox', 'vim'), programs=('vim',))
    platform = LinuxPlatform(home, {})
    cutoff = datetime.now(UTC) - timedelta(days=30)
    cutoff_text = cutoff.isoformat(sep=' ', timespec='minutes')
    with caplog.at_level(logging.DEBUG, logger='ulostfiles'):
        lost = list(find_lost_files(platform, names, cutoff=cutoff, ignore=('.ig*',)))
        list(find_lost_files(platform, names))
    assert [(p.name, r, d) for p, r, d in lost] == [
        ('.bash_history', 'stale',
         ('Key `bash` matches an installed name from `/src/bash`, but '
          f'nothing in it was accessed or modified since {cutoff_text}.')),
        ('.dangling', 'broken-link', f'Symbolic link to missing `{home}/missing`.'),
        ('.oldapp', 'not-installed', 'No installed name matches keys `oldapp`.'),
    ]
    assert caplog.messages[0] == f'Stale cutoff is {cutoff_text}.'
    assert set(caplog.messages[1:]) == {
        (f'Reporting `{home}/.bash_history`. Key `bash` matches an installed name from '
         f'`/src/bash`, but nothing in it was accessed or modified since {cutoff_text}.'),
        f'Reporting `{home}/.dangling`. Symbolic link to missing `{home}/missing`.',
        f'Ignoring `{home}/.ignored`. It matches ignore pattern `.ig*`.',
        (f'Skipping `{home}/.mozilla`. Its alias pattern `mozilla` for `firefox` matches '
         'installed name `firefox` from `/src/firefox`, and '
         f'`{home}/.mozilla` was accessed or modified after the cutoff.'),
        f'Reporting `{home}/.oldapp`. No installed name matches keys `oldapp`.',
        (f'Skipping `{home}/.viminfo`. Its key `viminfo` starts with installed program `vim` from '
         f'`/src/vim`, and `{home}/.viminfo` was accessed or modified after the cutoff.'),
        (f'Skipping `{home}/.vimrc`. Its key `vim` matches an installed name from `/src/vim`, and '
         f'`{home}/.vimrc` was accessed or modified after the cutoff.'),
        (f'Skipping `{home}/.bash_history`. Its key `bash` matches an installed name from '
         '`/src/bash`.'),
        f'Reporting `{home}/.ignored`. No installed name matches keys `ignored`.',
        (f'Skipping `{home}/.mozilla`. Its alias pattern `mozilla` for `firefox` matches '
         'installed name `firefox` from `/src/firefox`.'),
        (f'Skipping `{home}/.viminfo`. Its key `viminfo` starts with installed program `vim` from '
         '`/src/vim`.'),
        f'Skipping `{home}/.vimrc`. Its key `vim` matches an installed name from `/src/vim`.',
    }


def test_find_lost_files_application_names(home: Path,
                                           tmp_path_factory: pytest.TempPathFactory) -> None:
    data = tmp_path_factory.mktemp('share')
    (data / 'applications').mkdir()
    (data / 'applications' /
     'sh.tat.tnfoview.desktop').write_text('[Desktop Entry]\nName=Tatsh NFO Viewer\n')
    for rel in ('.config/Tatsh NFO Viewerrc', '.config/Tatsh NFO Viewrrc',
                '.local/state/Tatsh NFO Viewerstaterc', '.cache/tatsh-overlay-audit',
                '.config/TatshNFOViewer'):
        (home / rel).parent.mkdir(parents=True, exist_ok=True)
        (home / rel).touch()
    platform = LinuxPlatform(home, {'PATH': '', 'XDG_DATA_DIRS': str(data)})
    names = get_installed_names(platform, ())
    assert [p.relative_to(home).as_posix() for p, *_ in find_lost_files(platform, names)] == [
        '.cache/tatsh-overlay-audit', '.config/Tatsh NFO Viewrrc'
    ]


@pytest.mark.parametrize(('name', 'files', 'expected'), [
    ('.megarc', ('megatools',), []),
    ('.megarc', (), ['.megarc']),
    ('.nuget', ('dotnet-sdk',), []),
    ('.nuget', (), ['.nuget']),
    ('.project-outfox', ('outfox',), []),
    ('.project-outfox', (), ['.project-outfox']),
])
def test_find_lost_files_default_aliases(home: Path, name: str, files: tuple[str, ...],
                                         expected: list[str]) -> None:
    (home / name).touch()
    assert [p.name
            for p, *_ in find_lost_files(LinuxPlatform(home, {}), _names(files=files))] == expected


@pytest.mark.parametrize(('default_ignore', 'expected'), [(True, ['.foo']),
                                                          (False, ['.foo', '.profile'])])
def test_find_lost_files_default_ignore(home: Path, *, default_ignore: bool,
                                        expected: list[str]) -> None:
    for name in ('.foo', '.profile', '.ignored'):
        (home / name).mkdir()
    assert [
        p.name for p, *_ in find_lost_files(
            LinuxPlatform(home, {}), _names(), default_ignore=default_ignore, ignore=('.ignored',))
    ] == expected
