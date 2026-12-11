# ulostfiles

<!-- WISWA-GENERATED-README:START -->

[![Python versions](https://img.shields.io/pypi/pyversions/ulostfiles.svg?color=blue&logo=python&logoColor=white)](https://www.python.org/)
[![PyPI - Version](https://img.shields.io/pypi/v/ulostfiles)](https://pypi.org/project/ulostfiles/)
[![GitHub tag (with filter)](https://img.shields.io/github/v/tag/Tatsh/ulostfiles)](https://github.com/Tatsh/ulostfiles/tags)
[![License](https://img.shields.io/github/license/Tatsh/ulostfiles)](https://github.com/Tatsh/ulostfiles/blob/master/LICENSE.txt)
[![GitHub commits since latest release (by SemVer including pre-releases)](https://img.shields.io/github/commits-since/Tatsh/ulostfiles/v0.0.0/master)](https://github.com/Tatsh/ulostfiles/compare/v0.0.0...master)
[![CodeQL](https://github.com/Tatsh/ulostfiles/actions/workflows/codeql.yml/badge.svg)](https://github.com/Tatsh/ulostfiles/actions/workflows/codeql.yml)
[![QA](https://github.com/Tatsh/ulostfiles/actions/workflows/qa.yml/badge.svg)](https://github.com/Tatsh/ulostfiles/actions/workflows/qa.yml)
[![Tests](https://github.com/Tatsh/ulostfiles/actions/workflows/tests.yml/badge.svg)](https://github.com/Tatsh/ulostfiles/actions/workflows/tests.yml)
[![Coverage Status](https://coveralls.io/repos/github/Tatsh/ulostfiles/badge.svg?branch=master)](https://coveralls.io/github/Tatsh/ulostfiles?branch=master)
[![Dependabot](https://img.shields.io/badge/Dependabot-enabled-blue?logo=dependabot)](https://github.com/dependabot)
[![Documentation Status](https://readthedocs.org/projects/ulostfiles/badge/?version=latest)](https://ulostfiles.readthedocs.org/?badge=latest)
[![mypy](https://www.mypy-lang.org/static/mypy_badge.svg)](https://mypy-lang.org/)
[![uv](https://img.shields.io/badge/uv-261230?logo=astral)](https://docs.astral.sh/uv/)
[![pytest](https://img.shields.io/badge/pytest-zz?logo=Pytest&labelColor=black&color=black)](https://docs.pytest.org/en/stable/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Downloads](https://static.pepy.tech/badge/ulostfiles/month)](https://pepy.tech/project/ulostfiles)
[![Stargazers](https://img.shields.io/github/stars/Tatsh/ulostfiles?logo=github&style=flat)](https://github.com/Tatsh/ulostfiles/stargazers)
[![pre-commit.ci status](https://results.pre-commit.ci/badge/github/Tatsh/ulostfiles/master.svg)](https://results.pre-commit.ci/latest/github/Tatsh/ulostfiles/master)
[![Prettier](https://img.shields.io/badge/Prettier-black?logo=prettier)](https://prettier.io/)

[![@Tatsh](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fpublic.api.bsky.app%2Fxrpc%2Fapp.bsky.actor.getProfile%2F%3Factor=did%3Aplc%3Auq42idtvuccnmtl57nsucz72&query=%24.followersCount&label=Follow+%40Tatsh&logo=bluesky&style=social)](https://bsky.app/profile/Tatsh.bsky.social)
[![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-Tatsh-black?logo=buymeacoffee)](https://buymeacoffee.com/Tatsh)
[![Libera.Chat](https://img.shields.io/badge/Libera.Chat-Tatsh-black?logo=liberadotchat)](irc://irc.libera.chat/Tatsh)
[![Mastodon Follow](https://img.shields.io/mastodon/follow/109370961877277568?domain=hostux.social&style=social)](https://hostux.social/@Tatsh)
[![Patreon](https://img.shields.io/badge/Patreon-Tatsh2-F96854?logo=patreon)](https://www.patreon.com/Tatsh2)

<!-- WISWA-GENERATED-README:STOP -->

Find files in your home directory that are unlikely to be used any-more.

## Installation

```shell
pip install ulostfiles
```

## Usage

`ulostfiles` runs `scan` when no command is given. Add `-d` to show debug logs.

```shell
ulostfiles
ulostfiles scan --json --sort
```

Edit the configuration file with `config`. Each command takes one or more glob patterns.

```shell
ulostfiles config add-ignore '~/dev*' .cache/ruff
ulostfiles config remove-ignore .cache/ruff
ulostfiles config add-alias 'kcm*' plasma-desktop systemsettings
ulostfiles config remove-alias 'kcm*'
```
