"""Main script."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from operator import attrgetter
from pathlib import Path
from typing import TYPE_CHECKING, Literal, get_args
import csv
import json
import logging
import sys

from bascom import setup_logging
from typing_extensions import override
import click
import platformdirs
import tomlkit

from .typing import Config, Reason
from .utils import (
    DEFAULT_ALIASES,
    UnsupportedPlatform,
    find_lost_files,
    get_installed_names,
    get_package_databases,
    get_platform,
    load_config,
    load_config_document,
    save_config,
    simplify_pattern,
)

if TYPE_CHECKING:
    from collections.abc import Container, Iterable, Sequence

__all__ = ('main',)

log = logging.getLogger(__name__)

_CONTEXT_SETTINGS = {'help_option_names': ('-h', '--help')}
_DEFAULT_CONFIG = platformdirs.user_config_path('ulostfiles') / 'config.toml'
_REASON_WIDTH = max(len(reason) for reason in get_args(Reason))


class _DefaultGroup(click.Group):
    @override
    def parse_args(self, ctx: click.Context, args: list[str]) -> list[str]:
        if not args or (args[0] not in self.commands and args[0] not in ctx.help_option_names):
            args = ['scan', *args]
        return super().parse_args(ctx, args)


@click.group(cls=_DefaultGroup, context_settings=_CONTEXT_SETTINGS)
def main() -> None:
    """Find files in your home directory unlikely to be used any more. Runs scan by default."""


@main.command(context_settings=_CONTEXT_SETTINGS)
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
              default=_DEFAULT_CONFIG,
              help='Configuration file.',
              type=click.Path(dir_okay=False, path_type=Path))
@click.option('--csv',
              'output_format',
              flag_value='csv',
              help='Output CSV with path and reason columns.')
@click.option('-d', '--debug', help='Enable debug level logging.', is_flag=True)
@click.option(
    '--no-default-ignore',
    help=('Do not skip entries defined by the platform, such as ~/.profile and ~/Documents. '
          'Only patterns in the configuration file ignore list are skipped.'),
    is_flag=True)
@click.option('--no-config',
              help=('Ignore the configuration file and use only the built-in ignore list and '
                    'aliases.'),
              is_flag=True)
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
@click.option('-S', '--sort', 'sort_', help='Sort results by path.', is_flag=True)
def scan(config_path: Path,
         max_age: int,
         since: datetime | None,
         output_format: Literal['csv', 'json'] | None,
         *,
         debug: bool = False,
         no_config: bool = False,
         no_default_ignore: bool = False,
         reasons: bool = False,
         sort_: bool = False) -> None:
    """List files in your home directory that are unlikely to be used any more."""  # ruff: ignore[undocumented-raised-exception]
    setup_logging(debug=debug, loggers={'ulostfiles': {}})
    config: Config = {} if no_config else load_config(config_path)
    if no_default_ignore and not config.get('ignore'):
        click.echo(
            'There are zero conditions to work with. The built-in ignore list is disabled and no '
            'ignore patterns are configured.',
            err=True)
        raise click.exceptions.Exit(1)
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
                                     **platform.aliases,
                                     **config.get('aliases', {})
                                 },
                                 cutoff=cutoff,
                                 default_ignore=not no_default_ignore,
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


@main.group(context_settings=_CONTEXT_SETTINGS)
@click.option('-c',
              '--config',
              'config_path',
              default=_DEFAULT_CONFIG,
              help='Configuration file.',
              type=click.Path(dir_okay=False, path_type=Path))
@click.pass_context
def config(ctx: click.Context, config_path: Path) -> None:
    """Edit the configuration file."""
    ctx.obj = config_path


def _warn_missing(kind: str, values: Iterable[str], existing: Container[str]) -> None:
    for value in values:
        if value not in existing:
            click.echo(f'{kind} `{value}` is not in the configuration.', err=True)


def _simplify_patterns(ctx: click.Context, param: click.Parameter,
                       value: Sequence[str]) -> tuple[str, ...]:
    home = Path.home()
    simplified = tuple(simplify_pattern(p, home) for p in value)
    if outside := [
            p for p, s in zip(value, simplified, strict=True)
            if Path(s).is_absolute() or '..' in Path(s).parts
    ]:
        msg = f'These patterns are outside the home directory: {", ".join(outside)}.'
        raise click.BadParameter(msg, ctx, param)
    return simplified


@config.command('add-alias', context_settings=_CONTEXT_SETTINGS)
@click.argument('pattern')
@click.argument('programs', nargs=-1, required=True)
@click.pass_obj
def add_alias(config_path: Path, pattern: str, programs: Sequence[str]) -> None:
    """Mark entries matching a glob pattern as used by programs."""
    doc = load_config_document(config_path)
    if 'aliases' not in doc:
        doc['aliases'] = tomlkit.table()
    aliases = doc['aliases']
    aliases[pattern] = sorted({*map(str, aliases.get(pattern, ())), *programs})
    save_config(config_path, doc)


@config.command('add-ignore', context_settings=_CONTEXT_SETTINGS)
@click.argument('patterns', callback=_simplify_patterns, nargs=-1, required=True)
@click.pass_obj
def add_ignore(config_path: Path, patterns: Sequence[str]) -> None:
    """Never report paths matching glob patterns such as ~/dev*. Paths outside home are rejected."""
    doc = load_config_document(config_path)
    existing = tuple(map(str, doc.get('ignore', ())))
    home = Path.home()
    known = {simplify_pattern(p, home) for p in existing}
    doc['ignore'] = sorted({*existing, *(p for p in patterns if p not in known)})
    save_config(config_path, doc)


@config.command('remove-alias', context_settings=_CONTEXT_SETTINGS)
@click.argument('patterns', nargs=-1, required=True)
@click.pass_obj
def remove_alias(config_path: Path, patterns: Sequence[str]) -> None:
    """Remove aliases by glob pattern."""
    doc = load_config_document(config_path)
    aliases = doc.get('aliases', {})
    _warn_missing('Alias', patterns, aliases)
    for pattern in set(patterns) & set(aliases):
        del aliases[pattern]
    if not aliases and 'aliases' in doc:
        del doc['aliases']
    save_config(config_path, doc)


@config.command('remove-ignore', context_settings=_CONTEXT_SETTINGS)
@click.argument('patterns', callback=_simplify_patterns, nargs=-1, required=True)
@click.pass_obj
def remove_ignore(config_path: Path, patterns: Sequence[str]) -> None:
    """Remove glob patterns from the ignore list. Equivalent forms such as ~/dev and dev match."""
    doc = load_config_document(config_path)
    existing = tuple(map(str, doc.get('ignore', ())))
    home = Path.home()
    _warn_missing('Ignore pattern', patterns, {simplify_pattern(p, home) for p in existing})
    if remaining := [p for p in existing if simplify_pattern(p, home) not in patterns]:
        doc['ignore'] = remaining
    elif 'ignore' in doc:
        del doc['ignore']
    save_config(config_path, doc)
