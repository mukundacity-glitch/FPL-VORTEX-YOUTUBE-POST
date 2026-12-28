"""Save the owner's Day 2 script privately, or stage the last saved revision."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from .script_video import Bad, GROUPS, PLAYER_KEYS, fill, parse

SECRET = 'DAY2_SAVED_SCRIPT'
LIMIT = 48 * 1024


def check_snapshot(token, repository, run_id):
    """Repository secrets are captured at queue time, before job concurrency waits."""
    if not token or not re.fullmatch(r'[0-9]+', run_id):
        raise Bad('Cannot confirm the saved Day 2 revision. Check the Studio save token and run identity.')
    times = []
    for resource, field in ((f'secrets/{SECRET}', 'updated_at'), (f'runs/{run_id}', 'created_at')):
        try:
            result = subprocess.run(
                ['gh', 'api', f'repos/{repository}/actions/{resource}', '--jq', f'.{field}'],
                capture_output=True, timeout=30, env={**os.environ, 'GH_TOKEN': token}, check=False,
            )
            if result.returncode:
                raise ValueError('Metadata unavailable')
            stamp = datetime.fromisoformat(result.stdout.decode('utf-8').strip().replace('Z', '+00:00'))
            if stamp.utcoffset() is None:
                raise ValueError('Metadata timezone unavailable')
            times.append(stamp)
        except (OSError, subprocess.TimeoutExpired, ValueError):
            raise Bad('Cannot confirm the saved Day 2 revision. Check the Studio save token permissions; '
                      'no rendering started.') from None
    if times[0] >= times[1]:
        raise Bad('Saved Day 2 script changed while this run was queued. Start a new run with paste blank '
                  'to load the latest saved script.')


def prepare(fresh, saved, *, token, repository, output, run_id=None):
    """Reject invalid replacements before touching the saved secret or local file."""
    replacing = bool(fresh.strip())
    script = fresh if replacing else saved
    if not script.strip():
        raise Bad('No saved Day 2 script yet. Paste the complete script once.')
    if len(script.encode('utf-8')) > LIMIT:
        raise Bad('Day 2 script exceeds the private saved-script limit of 48 KB. Previous script unchanged.')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository):
        raise Bad('Cannot select Day 2 script: repository identity is invalid.')
    if not replacing and run_id is not None:
        check_snapshot(token, repository, run_id)
    names, sections = parse(script)
    common = {'gw'} | {f'{key.lower()}_{i}' for key, players in names.items()
                       for i in range(1, len(players) + 1)}
    for section in sections:
        available = common | PLAYER_KEYS if section['number'] in GROUPS else common
        for block in section['blocks']:
            for line in block:
                try:
                    fill(line['say'], dict.fromkeys(available, 0))
                except Bad:
                    raise Bad(f"Section {section['number']} contains an unavailable or malformed placeholder. "
                              'Previous saved script unchanged.') from None
    if replacing:
        if not token:
            raise Bad('Cannot save Day 2 script: STUDIO_SCRIPT_SAVE_TOKEN is missing. Previous script unchanged.')
        try:
            result = subprocess.run(
                ['gh', 'secret', 'set', SECRET, '--repo', repository],
                input=script.encode('utf-8'), capture_output=True, timeout=60,
                env={**os.environ, 'GH_TOKEN': token}, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise Bad('Day 2 script save could not be confirmed. Start a new run; no raw input is logged.') from None
        if result.returncode:
            raise Bad('Day 2 script save failed. Check the Studio save token permissions; no raw input is logged.')

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=output.parent,
                                         prefix=output.name + '.', delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(script)
        os.replace(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    print('New Day 2 script saved privately.' if replacing else 'Reusing the saved Day 2 script.')


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog='Example in GitHub Actions: python -m day2.saved_script '
               '--output "$RUNNER_TEMP/day2-script-input.txt". '
               'Reads paste from GITHUB_EVENT_PATH; blank reuses DAY2_SAVED_SCRIPT.',
    )
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    saved = os.environ.pop(SECRET, '')
    token = os.environ.pop('DAY2_SCRIPT_SAVE_TOKEN', '')
    try:
        event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text(encoding='utf-8'))
        prepare(event.get('inputs', {}).get('paste', ''), saved, token=token,
                repository=os.environ.get('GITHUB_REPOSITORY', ''), output=args.output,
                run_id=os.environ.get('GITHUB_RUN_ID'))
    except Bad as exc:
        parser.exit(1, str(exc) + '\n')


if __name__ == '__main__':
    main()
