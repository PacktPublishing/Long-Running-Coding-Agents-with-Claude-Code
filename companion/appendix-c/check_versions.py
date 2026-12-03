#!/usr/bin/env python3
"""Read local compatibility identities; never create a client or submit a prompt."""
import argparse
import importlib.metadata as metadata
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tomllib

PACKAGES = ('claude-agent-sdk', 'mcp', 'pytest', 'pytest-cov')


def binary_identity(path):
    if not path:
        return {'path': None, 'ok': False, 'error': 'executable not found'}
    result = {'path': str(Path(path).absolute()), 'resolved_path': str(Path(path).resolve())}
    try:
        run = subprocess.run([str(path), '--version'], capture_output=True, text=True,
                             timeout=15, check=False)
        result.update(exit_code=run.returncode, stdout=run.stdout.strip(), stderr=run.stderr.strip(),
                      ok=run.returncode == 0 and bool(run.stdout.strip()))
    except (OSError, subprocess.TimeoutExpired) as exc:
        result.update(ok=False, error=str(exc))
    return result


def collect(root):
    report = {'python': {'executable': sys.executable, 'version': platform.python_version()},
              'root': str(root), 'packages': {}, 'errors': [], 'live_tested': False}
    for name in PACKAGES:
        try:
            report['packages'][name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            report['packages'][name] = None
    try:
        project = tomllib.loads((root / 'companion/pyproject.toml').read_text())['project']
        lock = tomllib.loads((root / 'companion/uv.lock').read_text())
        if project['name'] != 'patchpilot-companion':
            raise ValueError('expected patchpilot-companion project')
        report['project'] = project
        report['lock_packages'] = {name: [p.get('version') for p in lock['package']
                                         if p['name'] == name]
                                   for name in ('patchpilot-companion',) + PACKAGES}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        report['errors'].append('companion metadata: ' + str(exc))
    standalone = binary_identity(shutil.which('claude'))
    report['standalone_cli'] = standalone
    if not standalone['ok']:
        report['errors'].append('standalone Claude identity unavailable')
    try:
        if report['packages']['claude-agent-sdk'] is None:
            raise ImportError('claude-agent-sdk is absent from this interpreter')
        import claude_agent_sdk as sdk
        bundled = Path(sdk.__file__).parent / '_bundled' / ('claude.exe' if sys.platform == 'win32' else 'claude')
        report['bundled_cli'] = binary_identity(bundled)
        if not report['bundled_cli']['ok']:
            report['errors'].append('SDK-bundled Claude identity unavailable')
        async def deny(_name, _args, _context):
            raise RuntimeError('option inspection must never dispatch permissions')
        fields = dict(tools=[], allowed_tools=[], setting_sources=[], strict_mcp_config=True,
                      mcp_servers={}, permission_mode='default', can_use_tool=deny,
                      cwd=root / 'companion', max_turns=1,
                      output_format={'type': 'json_schema', 'schema': {'type': 'object',
                          'properties': {'candidate_sha256': {'type': 'string'}},
                          'required': ['candidate_sha256'], 'additionalProperties': False}})
        options = sdk.ClaudeAgentOptions(**fields)
        report['option_fields'] = {key: getattr(options, key) == value for key, value in fields.items()}
        if not all(report['option_fields'].values()):
            report['errors'].append('constructed option fields differ from requested values')
    except (ImportError, AttributeError, TypeError, ValueError) as exc:
        report['errors'].append('SDK option inspection: ' + str(exc))
    report['ok'] = not report['errors']
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2],
                        help='checkout root containing companion/ (default: script checkout)')
    args = parser.parse_args()
    report = collect(args.root.resolve())
    print(json.dumps(report, indent=2))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
