<!-- markdownlint-configure-file {"MD024": { "siblings_only": true } } -->

# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.1/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [unreleased]

## [0.1.0] - 2026-12-19

### Added

- macOS support. Entries of `~/Library` directories (`Application Scripts`, `Application Support`,
  `Caches`, `Containers`, `Cookies`, `Group Containers`, `HTTPStorages`, `LaunchAgents`, `Logs`,
  `Preferences`, `Saved Application State`, and `WebKit`) are candidates. Application bundles,
  their helpers, Homebrew, and MacPorts identify installed software. `~/Library` directories of
  the scanning user are scanned, including when ulostfiles runs as root.
- `missing-program` reason for a launch agent whose program does not exist.
- macOS vendor domain whitelist. Bundle identifiers of applications in `/Applications` and
  `~/Applications` (helpers included, frameworks excluded) mark entries of `~/Library/Containers`
  and `~/Library/Preferences` with the same vendor domain as installed.
- `obsolete` reason for entries of removed Apple applications and services (Aperture, Dashboard,
  Front Row, Grab, iPhoto, iSync, iTunes, Network Utility, QuickTime Player 7, and social sharing
  extensions removed in macOS 10.14) when the running macOS release is newer than the last release
  that used them.

### Changed

- XDG base directories are scanned on every operating system and come from `XDG_*_HOME` variables
  or the home directory. Systems without a dedicated platform use the XDG platform.
- Match keys ignore a macOS team identifier or `group.` prefix and a `.binarycookies`, `.plist`, or
  `.savedState` suffix. Reverse-DNS names also match every prefix of three or more components.

## [0.0.1] - 2026-12-11

First release.

[unreleased]: https://github.com/Tatsh/ulostfiles/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Tatsh/ulostfiles/compare/v0.0.1...v0.1.0
[0.0.1]: https://github.com/Tatsh/ulostfiles/releases/tag/v0.0.1
