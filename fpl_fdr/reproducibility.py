"""Freeze once and verify incumbent forecasts from checksum-validated offline inputs.

Reference forecasts are reconstructed diagnostics, never claimed as live evidence.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from .config import load
from .temporal import canonical, sha

ABS_TOLERANCE = 1e-12
REL_TOLERANCE = 1e-12
NUMERIC = ('baseline_home_xg','baseline_away_xg','baseline_home_cs','baseline_away_cs')


def snapshot_manifest(root):
    files = {}
    for path in sorted(Path(root).rglob('*')):
        if path.is_file():
            if path.is_symlink():
                raise ValueError('Reference inputs must not be mutable external symlinks')
            files[str(path.relative_to(root))] = sha(path.read_bytes())
    if not all(p in files for p in ('bootstrap-static.json','fixtures.json','rebuild_inputs/fpl_core_refresh_report.json')):
        raise ValueError('Incomplete reference snapshot')
    return files


def freeze(snapshot, forecasts, destination):
    if Path(destination).exists():
        raise FileExistsError('An immutable reference already exists')
    rows = json.loads(Path(forecasts).read_text())
    _index(rows)
    payload = {'schema_version':1,'kind':'reconstructed incumbent reference; not live forecasts',
               'model_sha256':load()['source']['vortex_sha256'],
               'input_sha256':snapshot_manifest(snapshot),'predictions':rows,
               'absolute_tolerance':ABS_TOLERANCE,'relative_tolerance':REL_TOLERANCE}
    value = {**payload,'reference_sha256':sha(canonical(payload))}
    destination = Path(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    with destination.open('x') as handle:
        json.dump(value,handle,indent=2)
        handle.write('\n')
    return value


def _index(rows):
    if not isinstance(rows,list) or not rows:
        raise ValueError('Reference must contain forecast rows')
    indexed = {}
    for row in rows:
        key = row['fixture_id']
        if key in indexed:
            raise ValueError('Duplicate reference fixture')
        for field in NUMERIC:
            if not isinstance(row[field],(int,float)) or isinstance(row[field],bool) or not math.isfinite(row[field]):
                raise ValueError('Invalid reference prediction')
        indexed[key] = row
    return indexed


def compare(reference, rows):
    value = dict(reference)
    expected_hash = value.pop('reference_sha256')
    if sha(canonical(value))!=expected_hash or value['model_sha256']!=load()['source']['vortex_sha256']:
        raise ValueError('Reference checksum/model identity mismatch')
    if (value['absolute_tolerance'],value['relative_tolerance'])!=(ABS_TOLERANCE,REL_TOLERANCE):
        raise ValueError('Reference tolerance cannot be weakened')
    expected, actual = _index(value['predictions']), _index(rows)
    if expected.keys()!=actual.keys():
        raise ValueError('Reference fixture coverage mismatch')
    maximum = 0.
    for key, old in expected.items():
        new = actual[key]
        if old.keys()!=new.keys():
            raise ValueError('Reference forecast schema changed')
        for field, number in old.items():
            if field in NUMERIC:
                delta = abs(number-new[field])
                maximum = max(maximum,delta)
                if delta > ABS_TOLERANCE+REL_TOLERANCE*abs(number):
                    raise ValueError('Incumbent prediction differs beyond fixed tolerance')
            elif number!=new[field]:
                raise ValueError('Reference fixture/deadline/outcome identity changed')
    return {'status':'passed','fixtures':len(expected),'numeric_values':len(expected)*len(NUMERIC),
            'max_absolute_difference':maximum,'absolute_tolerance':ABS_TOLERANCE,
            'relative_tolerance':REL_TOLERANCE,'reference_sha256':expected_hash,
            'historical_point_in_time_certification':False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('freeze','verify'))
    parser.add_argument('--snapshot',type=Path,required=True)
    parser.add_argument('--reference',type=Path,required=True)
    parser.add_argument('--forecasts',type=Path,help='Previously computed baseline_predictions.json; required for freeze')
    parser.add_argument('--output',type=Path,help='Separate verification report; required for verify')
    parser.add_argument('--cache',type=Path,help='Separate offline replay working directory; required for verify')
    args = parser.parse_args()
    if args.reference.resolve().is_relative_to(args.snapshot.resolve()):
        parser.error('Reference must be outside the source snapshot')
    if args.cache and (args.cache.resolve().is_relative_to(args.snapshot.resolve()) or args.snapshot.resolve().is_relative_to(args.cache.resolve())):
        parser.error('Replay cache and source snapshot must be separate')
    if args.output and (args.output.resolve().is_relative_to(args.snapshot.resolve()) or args.output.resolve()==args.reference.resolve()):
        parser.error('Verification output cannot replace source/reference inputs')
    if args.action=='freeze':
        if not args.forecasts:
            parser.error('--forecasts required')
        freeze(args.snapshot,args.forecasts,args.reference)
    else:
        if not args.output or not args.cache:
            parser.error('--output and --cache required')
        reference = json.loads(args.reference.read_text())
        if snapshot_manifest(args.snapshot)!=reference['input_sha256']:
            raise ValueError('Reference input checksum mismatch')
        # Real incumbent execution; no substitution of expected predictions.
        from .baseline_audit import run
        from .source import module,collect
        from .feeds import Client
        from .temporal import instant
        config = load()
        args.cache.mkdir(parents=True,exist_ok=True)
        boot = json.loads((args.snapshot/'bootstrap-static.json').read_text())
        fixtures = json.loads((args.snapshot/'fixtures.json').read_text())
        receipt = json.loads((args.snapshot/'rebuild_inputs/fpl_core_refresh_report.json').read_text())
        core = args.snapshot/'rebuild_inputs/fpl_core_live'/receipt['commit']
        model = module(Client(args.cache/'feeds',config['source']),args.cache,config['source'])
        _,raw = collect(model,None,boot,fixtures,args.cache,instant(receipt['checked_at']),core)
        predictions = run(boot,fixtures,model,raw,args.cache/'replay')
        result = compare(reference,predictions)
        args.output.parent.mkdir(parents=True,exist_ok=True)
        if args.output.resolve()==args.reference.resolve():
            raise ValueError('Verification cannot overwrite a reference')
        args.output.write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(result))


if __name__=='__main__':
    main()
