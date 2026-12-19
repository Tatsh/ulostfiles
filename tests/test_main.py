from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING
import csv
import io
import json

import pytest

from ulostfiles.main import main
from ulostfiles.platforms import LinuxPlatform
from ulostfiles.utils import (
    DEFAULT_ALIASES,
    InstalledNames,
    LostFile,
    UnsupportedPlatform,
    load_config,
)

if TYPE_CHECKING:
    from click.testing import CliRunner
    from pytest_mock import MockerFixture


def test_main(runner: CliRunner, mocker: MockerFixture, home: Path) -> None:
    (home / '.oldapp').mkdir()
    (config :=
     home / 'config.toml').write_text("ignore = ['config.toml']\n[aliases]\noldapp = ['sh']\n")
    mocker.patch('sys.platform', 'linux')
    mocker.patch('ulostfiles.main.get_package_databases', return_value=())
    mocker.patch.object(LinuxPlatform, 'has_atime', return_value=False)
    mocker.patch('ulostfiles.main.get_installed_names', return_value=InstalledNames({}, {}))
    result = runner.invoke(main, ('-r', '-c', str(config)))
    assert result.exit_code == 0
    assert result.stdout == f'not-installed  \t{home / ".oldapp"}\n'
    assert 'Access times are disabled' in result.stderr
    mocker.patch('ulostfiles.main.get_installed_names',
                 return_value=InstalledNames({'sh': '/bin/sh'}, {'sh': '/bin/sh'}))
    result = runner.invoke(main, ('-c', str(config)))
    assert result.exit_code == 0
    assert not result.stdout


def test_main_unsupported_platform(runner: CliRunner, mocker: MockerFixture) -> None:
    mocker.patch('ulostfiles.main.get_platform', side_effect=UnsupportedPlatform)
    result = runner.invoke(main)
    assert result.exit_code == 1
    assert 'not supported' in result.stderr


@pytest.mark.parametrize(('args', 'has_atime', 'expected'), [
    (('-s', '2024-01-02'), True, datetime(2024, 1, 2).astimezone()),
    (('-s', '2024-01-02 03:04:05', '-a', '10'), True, datetime(2024, 1, 2, 3, 4, 5).astimezone()),
    (('-a', '0'), True, None),
    (('-s', '2024-01-02'), False, None),
    ((), True, timedelta(days=365)),
    (('-a', '7'), True, timedelta(days=7)),
])
def test_main_cutoff(runner: CliRunner, mocker: MockerFixture, home: Path, *, args: tuple[str, ...],
                     has_atime: bool, expected: datetime | timedelta | None) -> None:
    mocker.patch('ulostfiles.main.get_package_databases', return_value=())
    mocker.patch('sys.platform', 'linux')
    mocker.patch('ulostfiles.main.get_installed_names')
    mocker.patch.object(LinuxPlatform, 'has_atime', return_value=has_atime)
    find = mocker.patch('ulostfiles.main.find_lost_files', return_value=())
    result = runner.invoke(main, ('-c', str(home / 'missing.toml'), *args))
    assert result.exit_code == 0
    cutoff = find.call_args.kwargs['cutoff']
    if isinstance(expected, timedelta):
        assert abs(datetime.now(UTC) - expected - cutoff) < timedelta(minutes=1)
    else:
        assert cutoff == expected


def test_main_invalid_since(runner: CliRunner, home: Path) -> None:
    result = runner.invoke(main, ('-c', str(home / 'missing.toml'), '-s', 'yesterday'))
    assert result.exit_code == 2
    assert "'yesterday' does not match the formats" in result.stderr


def test_main_reasons_aligned(runner: CliRunner, mocker: MockerFixture, home: Path) -> None:
    mocker.patch('ulostfiles.main.get_package_databases', return_value=())
    mocker.patch('ulostfiles.main.get_installed_names')
    mocker.patch('ulostfiles.main.find_lost_files',
                 return_value=(LostFile(home / '.qt', 'stale',
                                        'd'), LostFile(home / '.qttest', 'not-installed', 'd'),
                               LostFile(home / 'media', 'broken-link',
                                        'd'), LostFile(home / 'agent.plist', 'missing-program',
                                                       'd')))
    result = runner.invoke(main, ('-r', '-c', str(home / 'missing.toml')))
    assert result.exit_code == 0
    assert result.stdout.splitlines() == [
        f'stale          \t{home}/.qt',
        f'not-installed  \t{home}/.qttest',
        f'broken-link    \t{home}/media',
        f'missing-program\t{home}/agent.plist',
    ]


def test_main_csv_and_json(runner: CliRunner, mocker: MockerFixture, home: Path) -> None:
    mocker.patch('ulostfiles.main.get_package_databases', return_value=())
    mocker.patch('ulostfiles.main.get_installed_names')
    mocker.patch('ulostfiles.main.find_lost_files',
                 side_effect=lambda *_, **__: iter((
                     LostFile(home / 'Tatsh NFO, "Viewrrc"', 'not-installed', 'No match.'),
                     LostFile(home / '.qt', 'stale', 'Old.'),
                 )))
    config = ('-c', str(home / 'missing.toml'))
    result = runner.invoke(main, (*config, '--csv'))
    assert result.exit_code == 0
    assert list(csv.reader(io.StringIO(result.stdout))) == [
        ['path', 'reason'],
        [f'{home}/Tatsh NFO, "Viewrrc"', 'not-installed'],
        [f'{home}/.qt', 'stale'],
    ]
    result = runner.invoke(main, (*config, '--json'))
    assert result.exit_code == 0
    assert json.loads(result.stdout) == [
        {
            'detail': 'No match.',
            'path': f'{home}/Tatsh NFO, "Viewrrc"',
            'reason': 'not-installed'
        },
        {
            'detail': 'Old.',
            'path': f'{home}/.qt',
            'reason': 'stale'
        },
    ]
    assert result.stdout.startswith('[\n  {\n    "detail": ')
    result = runner.invoke(main, (*config, '--json', '--csv'))
    assert result.stdout.startswith('path,reason')


@pytest.mark.parametrize(('args', 'expected'), [
    (('--sort',), ['/h/.cache/b', '/h/.cache/x/y', '/h/.cache-a', '/h/b']),
    (('-S', '-r'), ['/h/.cache/b', '/h/.cache/x/y', '/h/.cache-a', '/h/b']),
    (('--sort', '--csv'), ['/h/.cache/b', '/h/.cache/x/y', '/h/.cache-a', '/h/b']),
    (('--sort', '--json'), ['/h/.cache/b', '/h/.cache/x/y', '/h/.cache-a', '/h/b']),
    ((), ['/h/b', '/h/.cache-a', '/h/.cache/x/y', '/h/.cache/b']),
])
def test_main_sort(runner: CliRunner, mocker: MockerFixture, home: Path, args: tuple[str, ...],
                   expected: list[str]) -> None:
    mocker.patch('ulostfiles.main.get_package_databases', return_value=())
    mocker.patch('ulostfiles.main.get_installed_names')
    mocker.patch('ulostfiles.main.find_lost_files',
                 return_value=iter(
                     LostFile(Path(p), 'stale', 'd')
                     for p in ('/h/b', '/h/.cache-a', '/h/.cache/x/y', '/h/.cache/b')))
    result = runner.invoke(main, ('-c', str(home / 'missing.toml'), *args))
    assert result.exit_code == 0
    if '--json' in args:
        paths = [item['path'] for item in json.loads(result.stdout)]
    elif '--csv' in args:
        paths = [row[0] for row in list(csv.reader(io.StringIO(result.stdout)))[1:]]
    else:
        paths = [line.split('\t')[-1] for line in result.stdout.splitlines()]
    assert paths == expected


@pytest.mark.parametrize('args', [(), ('scan',), ('--sort',)])
def test_main_default_scan(runner: CliRunner, mocker: MockerFixture, home: Path,
                           args: tuple[str, ...]) -> None:
    mocker.patch('ulostfiles.main.get_package_databases', return_value=())
    mocker.patch('ulostfiles.main.get_installed_names')
    find = mocker.patch('ulostfiles.main.find_lost_files',
                        return_value=iter((LostFile(home / '.x', 'stale', 'd'),)))
    result = runner.invoke(main, args)
    assert result.exit_code == 0
    assert result.stdout == f'{home}/.x\n'
    find.assert_called_once()


@pytest.mark.parametrize('flag', ['-h', '--help'])
def test_main_help(runner: CliRunner, flag: str) -> None:
    result = runner.invoke(main, (flag,))
    assert result.exit_code == 0
    assert 'config' in result.stdout
    assert 'scan' in result.stdout


def test_main_unknown_command(runner: CliRunner, mocker: MockerFixture) -> None:
    find = mocker.patch('ulostfiles.main.find_lost_files')
    result = runner.invoke(main, ('missing',))
    assert result.exit_code == 2
    assert 'unexpected extra argument (missing)' in result.stderr
    find.assert_not_called()


def test_config_round_trip(runner: CliRunner, home: Path) -> None:
    config = home / 'config.toml'
    base = ('config', '-c', str(config))
    assert runner.invoke(main, (*base, 'add-alias', 'org.kde.*', 'foo')).exit_code == 0
    assert runner.invoke(main, (*base, 'add-ignore', '~/dev*')).exit_code == 0
    assert load_config(config) == {'aliases': {'org.kde.*': ['foo']}, 'ignore': ['dev*']}


def test_config_ignore(runner: CliRunner, home: Path) -> None:
    config = home / 'sub' / 'config.toml'
    base = ('config', '-c', str(config))
    result = runner.invoke(main, (*base, 'add-ignore', '~/dev*', './.cache//ruff/', f'{home}/dev*'))
    assert result.exit_code == 0
    assert config.read_text() == 'ignore = [".cache/ruff", "dev*"]\n'
    config.write_text('ignore = ["~/comfy", ".cache/ruff", "dev*", "/opt/x"]\n')
    result = runner.invoke(main, (*base, 'add-ignore', '.cache/mypy', f'{home}/comfy', '~/*x*'))
    assert config.read_text() == (
        'ignore = ["*x*", ".cache/mypy", ".cache/ruff", "/opt/x", "dev*", "~/comfy"]\n')
    result = runner.invoke(
        main, (*base, 'remove-ignore', f'{home}/.cache/ruff', '~/dev*', 'comfy/', 'nope'))
    assert result.exit_code == 0
    assert result.stderr == 'Ignore pattern `nope` is not in the configuration.\n'
    assert config.read_text() == 'ignore = ["*x*", ".cache/mypy", "/opt/x"]\n'
    result = runner.invoke(main, (*base, 'remove-ignore', '*x*', '.cache/mypy'))
    assert result.exit_code == 0
    assert config.read_text() == 'ignore = ["/opt/x"]\n'
    result = runner.invoke(main, (*base, 'remove-ignore', '.cache/mypy'))
    assert result.exit_code == 0
    assert 'not in the configuration' in result.stderr
    config.write_text('ignore = ["~/a"]\n')
    result = runner.invoke(main, (*base, 'remove-ignore', 'a'))
    assert result.exit_code == 0
    assert not config.read_text()
    result = runner.invoke(main, (*base, 'remove-ignore', 'a'))
    assert result.exit_code == 0
    assert result.stderr == 'Ignore pattern `a` is not in the configuration.\n'
    result = runner.invoke(main, (*base, 'add-ignore'))
    assert result.exit_code == 2


@pytest.mark.parametrize('command', ['add-ignore', 'remove-ignore'])
@pytest.mark.parametrize('pattern', ['/opt/x', '~/../x', '../x'])
def test_config_ignore_outside_home(runner: CliRunner, home: Path, command: str,
                                    pattern: str) -> None:
    config = home / 'config.toml'
    result = runner.invoke(main, ('config', '-c', str(config), command, '.a', pattern))
    assert result.exit_code == 2
    assert f'These patterns are outside the home directory: {pattern}.' in result.stderr
    assert not config.exists()


def test_config_alias(runner: CliRunner, home: Path) -> None:
    (config := home / 'config.toml').write_text('# Mine.\n[aliases]\n# Retain.\nfoo = ["bar"]\n')
    base = ('config', '-c', str(config))
    result = runner.invoke(main, (*base, 'add-alias', 'foo', 'baz', 'bar'))
    assert result.exit_code == 0
    result = runner.invoke(main, (*base, 'add-alias', 'x*', 'y'))
    assert config.read_text() == ('# Mine.\n[aliases]\n# Retain.\nfoo = ["bar", "baz"]\n'
                                  '"x*" = ["y"]\n')
    result = runner.invoke(main, (*base, 'add-ignore', '.a'))
    assert config.read_text().startswith('# Mine.\nignore = [".a"]\n')
    result = runner.invoke(main, (*base, 'remove-alias', 'foo', 'zz'))
    assert result.exit_code == 0
    assert result.stderr == 'Alias `zz` is not in the configuration.\n'
    result = runner.invoke(main, (*base, 'remove-alias', 'x*'))
    assert result.exit_code == 0
    assert 'aliases' not in config.read_text()
    (empty := home / 'empty.toml').write_text('')
    result = runner.invoke(main, ('config', '-c', str(empty), 'add-alias', 'a', 'b'))
    assert empty.read_text() == '[aliases]\na = ["b"]\n'
    result = runner.invoke(main, ('config', '-c', str(empty), 'remove-alias', 'zz', 'a'))
    assert not empty.read_text()
    result = runner.invoke(main, ('config', '-c', str(empty), 'remove-alias', 'a'))
    assert result.exit_code == 0


@pytest.mark.parametrize(('args', 'expected'), [((), True), (('--no-default-ignore',), False)])
def test_main_no_default_ignore(runner: CliRunner, mocker: MockerFixture, home: Path,
                                args: tuple[str, ...], *, expected: bool) -> None:
    mocker.patch('ulostfiles.main.get_package_databases', return_value=())
    mocker.patch('ulostfiles.main.get_installed_names')
    find = mocker.patch('ulostfiles.main.find_lost_files', return_value=())
    (config := home / 'config.toml').write_text("ignore = ['.x']\n")
    result = runner.invoke(main, ('-c', str(config), *args))
    assert result.exit_code == 0
    assert find.call_args.kwargs['default_ignore'] is expected


@pytest.mark.parametrize(('config_text', 'args'), [
    (None, ('--no-default-ignore',)),
    ('[aliases]\na = ["b"]\n', ('--no-default-ignore',)),
    ('ignore = []\n', ('--no-default-ignore',)),
    ("ignore = ['.x']\n", ('--no-default-ignore', '--no-config')),
])
def test_main_zero_conditions(runner: CliRunner, mocker: MockerFixture, home: Path,
                              config_text: str | None, args: tuple[str, ...]) -> None:
    find = mocker.patch('ulostfiles.main.find_lost_files')
    config = home / 'config.toml'
    if config_text is not None:
        config.write_text(config_text)
    result = runner.invoke(main, ('-c', str(config), *args))
    assert result.exit_code == 1
    assert result.stderr == ('There are zero conditions to work with. The built-in ignore list is '
                             'disabled and no ignore patterns are configured.\n')
    find.assert_not_called()


def test_main_no_config(runner: CliRunner, mocker: MockerFixture, home: Path) -> None:
    mocker.patch('sys.platform', 'linux')
    mocker.patch('ulostfiles.main.get_package_databases', return_value=())
    mocker.patch('ulostfiles.main.get_installed_names')
    find = mocker.patch('ulostfiles.main.find_lost_files', return_value=())
    (config := home / 'config.toml').write_text("ignore = ['.x']\n[aliases]\nmegarc = ['y']\n")
    result = runner.invoke(main, ('-c', str(config), '--no-config'))
    assert result.exit_code == 0
    assert find.call_args.kwargs['ignore'] == ()
    assert find.call_args.kwargs['aliases'] == {**DEFAULT_ALIASES, **LinuxPlatform.aliases}


def test_main_no_config_malformed(runner: CliRunner, mocker: MockerFixture, home: Path) -> None:
    mocker.patch('ulostfiles.main.get_package_databases', return_value=())
    mocker.patch('ulostfiles.main.get_installed_names')
    find = mocker.patch('ulostfiles.main.find_lost_files', return_value=())
    (config := home / 'config.toml').write_text('ignore = [\n')
    result = runner.invoke(main, ('-c', str(config), '--no-config'))
    assert result.exit_code == 0
    find.assert_called_once()


def test_main_config_aliases_override_platform(runner: CliRunner, mocker: MockerFixture,
                                               home: Path) -> None:
    mocker.patch('sys.platform', 'linux')
    mocker.patch('ulostfiles.main.get_package_databases', return_value=())
    mocker.patch('ulostfiles.main.get_installed_names')
    find = mocker.patch('ulostfiles.main.find_lost_files', return_value=())
    (config := home / 'config.toml').write_text("[aliases]\nmozilla = ['x']\nnuget = ['y']\n")
    result = runner.invoke(main, ('-c', str(config)))
    assert result.exit_code == 0
    aliases = find.call_args.kwargs['aliases']
    assert aliases['mozilla'] == ['x']
    assert aliases['nuget'] == ['y']
    assert aliases['kdeglobals'] == LinuxPlatform.aliases['kdeglobals']
