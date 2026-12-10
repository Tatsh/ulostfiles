"""Main script."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from operator import attrgetter
from pathlib import Path
from typing import Literal, get_args
import csv
import json
import logging
import sys

from bascom import setup_logging
import click
import platformdirs

from .typing import Reason
from .utils import (
    DEFAULT_ALIASES,
    UnsupportedPlatform,
    find_lost_files,
    get_installed_names,
    get_package_databases,
    get_platform,
    load_config,
)

__all__ = ('main',)

log = logging.getLogger(__name__)

_REASON_WIDTH = max(len(reason) for reason in get_args(Reason))


@click.command(context_settings={'help_option_names': ('-h', '--help')})
@click.option('-a',
              '--max-age',
              default=365,
              help=('Report entries of installed programs not accessed or modified in this many '
                    'days. 0 disables the check.'),
              metavar='DAYS',
              type=click.IntRange(min=0))
@click.option('-c',
              '--config',
              'config_path',
              default=platformdirs.user_config_path('ulostfiles') / 'config.toml',
              help='Configuration file.',
              type=click.Path(dir_okay=False, path_type=Path))
@click.option('--csv',
              'output_format',
              flag_value='csv',
              help='Output CSV with path and reason columns.')
@click.option('-d', '--debug', help='Enable debug level logging.', is_flag=True)
@click.option('--json',
              'output_format',
              flag_value='json',
              help='Output a JSON array of objects with detail, path, and reason keys.')
@click.option('-r',
              '--reasons',
              help='Prefix each path with the reason it is reported.',
              is_flag=True)
@click.option('-s',
              '--since',
              help=('Report entries of installed programs not accessed or modified since this '
                    'local date or time. Overrides --max-age.'),
              metavar='DATE',
              type=click.DateTime())
@click.option('--sort', 'sort_', help='Sort results by path.', is_flag=True)
def main(config_path: Path,
         max_age: int,
         since: datetime | None,
         output_format: Literal['csv', 'json'] | None,
         *,
         debug: bool = False,
         reasons: bool = False,
         sort_: bool = False) -> None:
    """Find files in your home directory that are unlikely to be used any more."""  # ruff: ignore[docstring-missing-exception]
    setup_logging(debug=debug, loggers={'ulostfiles': {}})
    config = load_config(config_path)
    try:
        platform = get_platform(Path.home())
    except UnsupportedPlatform as e:
        click.echo('This operating system is not supported.', err=True)
        raise click.exceptions.Exit(1) from e
    cutoff = (since.astimezone() if since else datetime.now(UTC) -
              timedelta(days=max_age) if max_age else None)
    if cutoff and not platform.has_atime(platform.home):
        log.warning('Access times are disabled for `%s`. Disabling the stale check.', platform.home)
        cutoff = None
    lost_files = find_lost_files(platform,
                                 get_installed_names(platform, get_package_databases()),
                                 aliases={
                                     **DEFAULT_ALIASES,
                                     **config.get('aliases', {})
                                 },
                                 cutoff=cutoff,
                                 ignore=config.get('ignore', ()))
    if sort_:
        lost_files = iter(sorted(lost_files, key=attrgetter('path')))
    match output_format:
        case 'csv':
            writer = csv.writer(sys.stdout)
            writer.writerow(('path', 'reason'))
            writer.writerows((str(lost.path), lost.reason) for lost in lost_files)
        case 'json':
            click.echo(
                json.dumps([{
                    'detail': lost.detail,
                    'path': str(lost.path),
                    'reason': lost.reason
                } for lost in lost_files],
                           indent=2,
                           sort_keys=True))
        case _:
            for lost in lost_files:
                click.echo(
                    f'{lost.reason:<{_REASON_WIDTH}}\t{lost.path}' if reasons else str(lost.path))
