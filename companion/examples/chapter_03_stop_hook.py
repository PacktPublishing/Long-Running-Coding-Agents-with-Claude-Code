"""Local Stop-hook bridge; never a release/merge authorization gate."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-root', required=True, type=Path)
    args = parser.parse_args()
    event = json.load(sys.stdin)
    if event.get('stop_hook_active'):
        # Avoid indefinite automatic continuations. A failed receipt stays failed.
        print('{}')
        return
    args.run_root.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix='stop-', dir=args.run_root))
    try:
        result = subprocess.run(['patchpilot', 'verify', '--contract', 'examples/pagination-contract.json',
                                 '--run-dir', str(run)], capture_output=True, text=True, timeout=40)
    except (OSError, subprocess.TimeoutExpired) as error:
        (run / 'hook-error.txt').write_text(str(error))
        print(json.dumps({'decision': 'block', 'reason': f'Verifier unavailable; inspect {run}. Stop for operator review.'}))
        return
    (run / 'hook-process.json').write_text(json.dumps({'exit_code': result.returncode,
             'stdout': result.stdout, 'stderr': result.stderr}, indent=2))
    if result.returncode:
        print(json.dumps({'decision': 'block', 'reason':
              f'Protected verification did not pass (exit {result.returncode}). Inspect {run}. '
              'Do not modify protected tests or broaden permissions.'}))
    else:
        print('{}')


if __name__ == '__main__':
    main()
