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
from ulostfiles.utils import InstalledNames, LostFile, UnsupportedPlatform

if TYPE_CHECKING:
    from click.testing import CliRunner
    from pytest_mock import MockerFixture


def test_main(runner: CliRunner, mocker: MockerFixture, home: Path) -> None:
    (home / '.oldapp').mkdir()
    (config :=
     home / 'config.toml').write_text("ignore = ['config.toml']\n[aliases]\noldapp = ['sh']\n")
    mocker.patch('ulostfiles.main.get_package_databases', return_value=())
    mocker.patch.object(LinuxPlatform, 'has_atime', return_value=False)
    mocker.patch('ulostfiles.main.get_installed_names', return_value=InstalledNames({}, {}))
    result = runner.invoke(main, ('-r', '-c', str(config)))
    assert result.exit_code == 0
    assert result.stdout == f'not-installed\t{home / ".oldapp"}\n'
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
                               LostFile(home / 'media', 'broken-link', 'd')))
    result = runner.invoke(main, ('-r', '-c', str(home / 'missing.toml')))
    assert result.exit_code == 0
    assert result.stdout.splitlines() == [
        f'stale        \t{home}/.qt',
        f'not-installed\t{home}/.qttest',
        f'broken-link  \t{home}/media',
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
    (('--sort', '-r'), ['/h/.cache/b', '/h/.cache/x/y', '/h/.cache-a', '/h/b']),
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
