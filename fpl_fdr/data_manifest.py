"""Offline provenance inventory and opt-in immutable ingestion; never selects a model.

Run ``python -m fpl_fdr.data_manifest --help``. No network calls or provider keys.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

REGISTRY = Path(__file__).with_name('data_sources.json')
DATE_FIELDS = ('kickoff_time', 'match_date', 'date', 'deadline_time', 'source_timestamp',
               'forecast_timestamp', 'generated_at', 'source_snapshot_at', 'retrieved_at')
FORBIDDEN_FEATURES = {'xp', 'ep_this'}


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def timestamp(value: str) -> str:
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Timezone-aware timestamp required')
    return parsed.astimezone(timezone.utc).isoformat()


def safe_url(value: str) -> str:
    """Registry URLs must never carry userinfo, fragments or query credentials."""
    parsed = urlsplit(value)
    if parsed.scheme != 'https' or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('Public HTTPS source URL without query or credentials required')
    return value


def load_registry(path: Path = REGISTRY) -> dict:
    registry = json.loads(path.read_text())
    if registry.get('schema_version') != 1 or not registry.get('sources'):
        raise ValueError('Unsupported registry schema')
    ids = set()
    for source in registry['sources']:
        sid = source['id']
        if not re.fullmatch(r'[a-z0-9_-]+', sid) or sid in ids:
            raise ValueError('Invalid or duplicate source ID')
        ids.add(sid)
        for field in ('provider', 'license', 'usage', 'point_in_time', 'production', 'consumer_paths', 'schema', 'refresh'):
            if field not in source:
                raise ValueError('Incomplete source registration: '+sid)
        safe_url(source['url'])
        if source['usage'].get('ingest_allowed') and not source['usage'].get('evidence'):
            raise ValueError('Permission evidence required for ingestion')
        if source.get('sha256') and not re.fullmatch(r'[a-f0-9]{64}', source['sha256']):
            raise ValueError('Invalid SHA-256')
    return registry


def _type(value):
    if value is None:
        return 'null'
    if isinstance(value, bool):
        return 'boolean'
    if isinstance(value, int):
        return 'integer'
    if isinstance(value, float):
        return 'number'
    if isinstance(value, str):
        return 'string'
    return 'object' if isinstance(value, dict) else 'array'


def validate_rows(rows: list[dict], schema: dict) -> None:
    """Validate every row before ingestion; no coercion or implicit missing values."""
    if not isinstance(rows, list) or (not rows and not schema.get('allow_empty', False)):
        raise ValueError('Missing records')
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Record must be an object')
        for key, expected in schema.get('required', {}).items():
            if key not in row or _type(row[key]) not in expected:
                raise ValueError('Required field/type mismatch: '+key)
        key = tuple(json.dumps(row.get(k), sort_keys=True) for k in schema.get('primary_key', []))
        if key and (any(row.get(k) is None for k in schema['primary_key']) or key in seen):
            raise ValueError('Null or duplicate primary key')
        seen.add(key)
        for key in schema.get('nonnegative', []):
            value = row.get(key)
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0):
                raise ValueError('Invalid nonnegative number: '+key)
        for key in schema.get('probabilities', []):
            value = row.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError('Invalid probability: '+key)
        for key in schema.get('timestamps', []):
            timestamp(row[key])


def _tables(data, prefix='$'):
    """Report table metadata, including nested collections, without copying records."""
    if isinstance(data, list):
        if not data or all(isinstance(row, dict) for row in data):
            yield prefix, data
        # Repeated nested arrays have their own semantics; do not count sample rows as full tables.
    elif isinstance(data, dict):
        for key, value in sorted(data.items()):
            if isinstance(value, (list, dict)):
                yield from _tables(value, prefix+'.'+str(key))


def _table_report(name, rows):
    fields, dates = {}, []
    for row in rows:
        for key, value in row.items():
            fields.setdefault(key, set()).add(_type(value))
            if key in DATE_FIELDS and isinstance(value, str):
                try:
                    dates.append(timestamp(value))
                except ValueError:
                    # Calendar-only dates are coverage labels, never availability evidence.
                    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
                        dates.append(value)
    canonical = [json.dumps(row, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False) for row in rows]
    return {'table': name, 'record_count': len(rows), 'fields': {k: sorted(v) for k,v in sorted(fields.items())},
            'duplicate_rows': len(canonical)-len(set(canonical)),
            'date_min': min(dates) if dates else None, 'date_max': max(dates) if dates else None,
            'date_fields': sorted(set(DATE_FIELDS)&set(fields)),
            'forbidden_forecasting_features': sorted(k for k in fields if k.lower() in FORBIDDEN_FEATURES)}


def inspect_file(path: Path) -> dict:
    """Read local CSV/JSON/gzip/SQLite/Parquet without executing source code."""
    raw = path.read_bytes()
    result = {'path': str(path), 'sha256': digest(raw), 'bytes': len(raw), 'tables': [],
              'quality': 'inspected', 'point_in_time_safe': False}
    data, suffix = raw, path.suffix.lower()
    if suffix == '.gz':
        data = gzip.decompress(raw)
        suffix = Path(path.stem).suffix.lower()
        result['sha256_uncompressed'] = digest(data)
    if suffix in ('.json', '.csv', '.tsv'):
        if suffix == '.json':
            value = json.loads(data, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite JSON')))
            if isinstance(value, dict):
                result['claimed_provenance'] = {k:value[k] for k in ('source_repository','source_commit','source_snapshot_at','generated_at')
                                                if isinstance(value.get(k), (str, int))}
            result['tables'] = [_table_report(n,r) for n,r in _tables(value)]
            if not result['tables'] and isinstance(value, dict):
                result['tables'] = [_table_report('$object', [value])]
        else:
            rows = list(csv.DictReader(io.StringIO(data.decode('utf-8-sig')), delimiter='\t' if suffix=='.tsv' else ','))
            if any(None in row or None in row.values() for row in rows):
                raise ValueError('Ragged CSV')
            result['tables'] = [_table_report('$', rows)]
    elif suffix in ('.sqlite', '.sqlite3', '.db'):
        with sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True) as con:
            names = con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
            for (name,) in names:
                quoted = '"'+name.replace('"','""')+'"'
                columns = [r[1] for r in con.execute('PRAGMA table_info('+quoted+')')]
                result['tables'].append({'table':name, 'record_count':con.execute('SELECT count(*) FROM '+quoted).fetchone()[0],
                                         'fields': columns, 'date_min':None, 'date_max':None})
    elif suffix == '.parquet':
        # pyarrow is optional; never add a paid or network dependency for discovery.
        try:
            import pyarrow.parquet as pq
        except ImportError:
            result['quality'] = 'BLOCKED: optional pyarrow not installed'
        else:
            meta = pq.read_metadata(path)
            result['tables'] = [{'table':'$', 'record_count':meta.num_rows, 'fields':meta.schema.names, 'date_min':None, 'date_max':None}]
    else:
        result['quality'] = 'checksum only; non-tabular asset/model'
    result['record_count'] = sum(t['record_count'] for t in result['tables'])
    return result


def mark_duplicates(records: list[dict]) -> None:
    seen = {}
    for row in records:
        key = row.get('sha256_uncompressed', row['sha256'])
        row['duplicate_of'] = seen.get(key)
        seen.setdefault(key, row['repository']+':'+row['path'])


def canonical_ids(boot: dict, fixtures: list[dict], season: str, observed_at: str) -> dict:
    """Stable provider codes, season-local IDs and explicit mappings; never fuzzy names.

    These are source-anchored identities. Other providers require reviewed mapping rows.
    Membership is observed at this snapshot, not retrospectively valid for the season.
    """
    from .feeds import bootstrap as validate_bootstrap, fixtures as validate_fixtures
    validate_bootstrap(boot)
    validate_fixtures(fixtures)
    observed_at = timestamp(observed_at)
    if not re.fullmatch(r'\d{4}-\d{2}', season) or int(season[-2:]) != (int(season[:4])+1)%100:
        raise ValueError('Invalid season')
    teams, players = {}, []
    for row in boot['teams']:
        if not isinstance(row.get('code'), int) or row['code'] <= 0:
            raise ValueError('Stable team code required')
        teams[row['id']] = {'team_uid':f"fpl:team:{row['code']}", 'season':season, 'fpl_team_id':row['id'],
                            'source_team_id':row['code'], 'canonical_name':row['name'], 'short_name':row['short_name'],
                            'observed_at':observed_at, 'valid_from':None, 'valid_to':None}
    if len({t['team_uid'] for t in teams.values()}) != len(teams):
        raise ValueError('Duplicate stable team code')
    for row in boot['elements']:
        if not isinstance(row.get('code'), int) or row['code'] <= 0 or row['team'] not in teams:
            raise ValueError('Invalid stable player/team identity')
        players.append({'player_uid':f"fpl:player:{row['code']}", 'season':season, 'fpl_element_id':row['id'],
                        'source_player_id':row['code'], 'team_uid':teams[row['team']]['team_uid'],
                        'position':row['element_type'], 'observed_at':observed_at, 'valid_from':None, 'valid_to':None})
    if len({p['player_uid'] for p in players}) != len(players):
        raise ValueError('Duplicate stable player code')
    mapped = []
    for row in fixtures:
        if row['team_h'] not in teams or row['team_a'] not in teams:
            raise ValueError('Unmapped fixture team')
        mapped.append({'fixture_uid':f"fpl:PL:{season}:{row['id']}", 'competition':'PL', 'season':season,
                       'source_fixture_id':row['id'], 'home_team_uid':teams[row['team_h']]['team_uid'],
                       'away_team_uid':teams[row['team_a']]['team_uid'], 'scheduled_kickoff_utc':row.get('kickoff_time'),
                       'gameweek':row.get('event'), 'observed_at':observed_at})
    return {'schema_version':1, 'teams':list(teams.values()), 'players':players, 'fixtures':mapped}


def ingest(path: Path, source: dict, store: Path, *, expected_sha256: str, observed_at: str,
           source_as_of: str | None = None) -> dict:
    """Append verified JSON/CSV observations; changed payloads never overwrite history.

    Each source must have explicit permission AND a non-empty row schema. This is
    an offline building block: no automatic expansion of provider collection.
    """
    if not source['usage'].get('ingest_allowed') or not source['usage'].get('evidence'):
        raise ValueError('Source not approved for ingestion')
    safe_url(source['url'])
    if not re.fullmatch(r'[a-z0-9_-]+', source['id']):
        raise ValueError('Invalid source ID')
    schema = source['schema']
    if not schema.get('required'):
        raise ValueError('Explicit row schema required')
    raw = path.read_bytes()
    if not re.fullmatch(r'[a-f0-9]{64}', expected_sha256) or digest(raw) != expected_sha256:
        raise ValueError('Input checksum mismatch')
    observed_at = timestamp(observed_at)
    source_as_of = timestamp(source_as_of) if source_as_of else None
    if source_as_of and source_as_of > observed_at:
        raise ValueError('Source as-of later than observation')
    if path.suffix == '.json':
        rows = json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite JSON')))
    elif path.suffix == '.csv':
        rows = list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
    else:
        raise ValueError('Ingestion supports explicit JSON row arrays or CSV')
    validate_rows(rows, schema)
    receipt = {'source_id':source['id'], 'url':source['url'], 'sha256':expected_sha256,
               'source_version':source.get('version'), 'license':source['license'],
               'observed_at':observed_at, 'source_as_of':source_as_of,
               'schema_version':1, 'record_count':len(rows), 'point_in_time_safe':False,
               'usage':source['usage'], 'transform_version':'fdr-provenance-1'}
    receipt_id = digest(json.dumps(receipt, sort_keys=True).encode())
    store.mkdir(parents=True, exist_ok=True)
    blobs = store/'blobs'
    blobs.mkdir(exist_ok=True)
    target = blobs/expected_sha256
    try:
        with target.open('xb') as handle:
            handle.write(raw)
    except FileExistsError:
        if digest(target.read_bytes()) != expected_sha256:
            raise ValueError('Stored blob checksum mismatch') from None
    with sqlite3.connect(store/'observations.sqlite3') as con:
        con.execute('CREATE TABLE IF NOT EXISTS observations (receipt_id TEXT PRIMARY KEY, source_id TEXT NOT NULL, sha256 TEXT NOT NULL, observed_at TEXT NOT NULL, receipt TEXT NOT NULL)')
        con.execute('INSERT OR IGNORE INTO observations VALUES (?,?,?,?,?)',
                    (receipt_id,source['id'],expected_sha256,observed_at,json.dumps(receipt,sort_keys=True)))
    return {**receipt, 'receipt_id':receipt_id, 'blob':'blobs/'+expected_sha256}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--registry',type=Path,default=REGISTRY)
    parser.add_argument('--input',type=Path,help='Local JSON/CSV/gzip/SQLite/Parquet payload to inspect')
    parser.add_argument('--output',type=Path,required=True,help='Separate audit report; never a production delivery folder')
    parser.add_argument('--source',help='Source ID; required for incremental ingestion')
    parser.add_argument('--store',type=Path,help='Opt-in append-only observation store')
    parser.add_argument('--sha256',help='Expected input SHA-256 (required for ingestion)')
    parser.add_argument('--observed-at',help='Timezone-aware observation time (required for ingestion)')
    parser.add_argument('--source-as-of')
    args = parser.parse_args()
    if args.output.resolve() == args.registry.resolve() or (args.input and args.output.resolve() == args.input.resolve()):
        parser.error('Audit output must not replace registry or source input')
    registry = load_registry(args.registry)
    result = {'schema_version':1, 'sources':len(registry['sources']),
              'production_sources':[s['id'] for s in registry['sources'] if s['production']],
              'prediction_changes':False, 'input':inspect_file(args.input) if args.input else None}
    if args.store:
        if not all((args.source,args.input,args.sha256,args.observed_at)):
            parser.error('Ingestion requires --source --input --sha256 --observed-at')
        sources = {s['id']:s for s in registry['sources']}
        result['receipt'] = ingest(args.input,sources[args.source],args.store,expected_sha256=args.sha256,
                                   observed_at=args.observed_at,source_as_of=args.source_as_of)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
