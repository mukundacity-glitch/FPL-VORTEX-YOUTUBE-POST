"""Repeatable local repository survey; consumes read-only checkouts, never clones.

Usage: python -m fpl_fdr.inventory --checkouts /path/to/checkouts --output report.json
Private repositories may be supplied as local, authenticated exports with a
``.provenance.json`` file containing repository, commit and snapshot timestamp.
Only schema/checksum metadata is exported; no raw football or private squad rows.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import quote

from .data_manifest import digest, inspect_file, mark_duplicates

SUFFIXES = {'.csv','.tsv','.json','.gz','.sqlite','.sqlite3','.db','.parquet'}


def survey(checkouts: Path) -> dict:
    repositories, records = [], []
    for root in sorted(checkouts.iterdir()):
        if not root.is_dir():
            continue
        if (root/'.git').exists():
            def git(*args):
                return subprocess.check_output(['git',*args],cwd=root,text=True).strip()
            repo = git('config','--get','remote.origin.url').removesuffix('.git').removeprefix('https://github.com/')
            commit = git('rev-parse','HEAD')
            stamp = git('show','-s','--format=%cI','HEAD')
            paths = git('ls-files').splitlines()
            origin = 'git checkout'
        elif (root/'.provenance.json').exists():
            info = json.loads((root/'.provenance.json').read_text())
            repo, commit, stamp = info['repository'], info['commit'], info['snapshot_timestamp']
            paths = [str(p.relative_to(root)) for p in root.rglob('*') if p.is_file() and p.name!='.provenance.json']
            origin = 'authenticated selected-file export; tree reviewed separately'
        else:
            continue
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo) or not re.fullmatch(r'[a-f0-9]{40}', commit):
            raise ValueError('Repository identity must be public owner/name plus immutable commit')
        selected = []
        for name in sorted(paths):
            path = Path(name)
            # News publishing queues, dependency locks, skills and synthetic UI fixtures
            # are not historical football datasets. Record the scope rather than claim reuse.
            if any(part in path.parts for part in ('outbox','queue','node_modules','.agents','.codex','tests')):
                continue
            if path.name in ('package.json','package-lock.json','tsconfig.json'):
                continue
            if (path.suffix in SUFFIXES or ('forecast' in path.name.lower() and path.suffix in ('.py','.ts'))
                    or ('models' in path.parts and path.suffix in ('.py','.ts'))
                    or (name.startswith('src/fpl/') and path.suffix=='.ts')):
                selected.append(name)
        repositories.append({'repository':repo,'commit':commit,'snapshot_timestamp':stamp,
                             'inspection':origin,'tracked_files':len(paths),'selected_files':len(selected),
                             'source_modified':False,'license':'See per-file upstream attribution; no blanket data license inferred'})
        for name in selected:
            path = root/name
            if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
                raise ValueError('Inventory cannot follow source symlinks')
            try:
                row = inspect_file(path)
            except (ValueError,OSError,UnicodeError,EOFError) as error:
                row = {'path':name,'sha256':digest(path.read_bytes()),'quality':'BLOCKED: '+type(error).__name__,
                       'tables':[], 'record_count':None}
            row.update(path=name,repository=repo,source_commit=commit,snapshot_timestamp=stamp,
                       source_url='https://github.com/'+repo+'/blob/'+commit+'/'+quote(name,safe='/'),
                       last_updated_timestamp=None,last_updated_limitation='Per-file last modification not proven by shallow checkout',
                       original_provider=row.get('claimed_provenance',{}).get('source_repository','Unverified; inspect source receipts and DATA_SOURCES.md'),
                       license='Upstream permissions unresolved; reference only',
                       permitted_usage='inventory metadata only',point_in_time_safe=False,
                       approved_destination='immutable reference only; no raw-data import',
                       missing_fields='See capability matrix in DATA_SOURCES.md; schema alone does not prove semantic completeness')
            records.append(row)
    mark_duplicates(records)
    return {'schema_version':1,'repositories':repositories,'files':records,
            'scope':'All structured tracked candidates outside editorial queues, dependencies and tests; no model executed',
            'raw_data_copied':False,'limitation':'No inferred historical availability, field semantics or permission from repository ownership'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkouts',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    report=survey(args.checkouts)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    main()
