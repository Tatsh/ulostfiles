<!-- markdownlint-configure-file {"MD024": { "siblings_only": true } } -->

# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.1/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [unreleased]

### Added

- `config` command group for editing the TOML configuration file with comments preserved:
  - `config add-ignore` and `config remove-ignore` add and remove ignore patterns. Patterns are
    stored in simplest form (`~/dev*` and `$HOME/dev*` become `dev*`, and redundant separators and
    trailing slashes are removed). Patterns outside the home directory are rejected.
  - `config add-alias` and `config remove-alias` add and remove aliases mapping a pattern to
    programs.
- `scan --no-default-ignore` option to stop skipping platform-defined entries (such as
  `~/.profile`) and XDG user directories (such as `~/Documents`). Configured ignore patterns are
  still skipped.
- Default aliases for `.megarc` (`megatools`) and `.nuget` (`dotnet-sdk`).

### Changed

- Scanning moved to the `scan` command. `scan` runs when no command is given, and its options (such
  as `--json` and `--sort`) still work without the command name.

## [0.0.1] - 2026-00-00

First version.

[unreleased]: https://github.com/Tatsh/ulostfiles/compare/v0.0.0...HEAD
[0.0.1]: https://github.com/Tatsh/ulostfiles/releases/tag/v0.0.0
