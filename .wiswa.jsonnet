local utils = import 'utils.libjsonnet';

{
  uses_user_defaults: true,
  description: 'Find files in your home directory that are unlikely to be used any-more.',
  keywords: [
    'cleanup',
    'dotfiles',
    'gentoo',
    'lostfiles',
    'orphaned files',
    'xdg',
  ],
  project_name: 'ulostfiles',
  version: '0.0.1',
  want_main: true,
  want_flatpak: true,
  publishing+: { flathub: 'sh.tat.ulostfiles' },
  security_policy_supported_versions: { '0.0.x': ':white_check_mark:' },
  docs_conf+: {
    config+: {
      intersphinx_mapping+: {
        click: ['https://click.palletsprojects.com/en/latest/', null],
        platformdirs: ['https://platformdirs.readthedocs.io/en/latest/', null],
        tomlkit: ['https://tomlkit.readthedocs.io/en/latest/', null],
        'typing-extensions': ['https://typing-extensions.readthedocs.io/en/latest/', null],
      },
    },
  },
  pyproject+: {
    tool+: {
      coverage+: {
        report+: { omit+: ['ulostfiles/typing.py'] },
        run+: { omit+: ['ulostfiles/typing.py'] },
      },
      poetry+: {
        dependencies+: {
          platformdirs: utils.latestPypiPackageVersionCaret('platformdirs'),
          tomlkit: utils.latestPypiPackageVersionCaret('tomlkit'),
        },
      },
    },
  },
}
