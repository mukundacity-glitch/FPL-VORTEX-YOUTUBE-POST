"""Rebuildable historical database of original production evidence.

The original compressed run snapshots are the backup, not a reconstructed ledger.
Only provider-confirmed, unchanged pre-deadline files can supply live evidence.
No new upstream data collection or licence permission is granted here.
"""
from __future__ import annotations

from collections import Counter
import gzip
import hashlib
import io
import json
import math
import os
import tempfile
import re
import sqlite3
from pathlib import Path

from .temporal import instant
from .forward import advance, horizon, valid_prediction, REVISION

MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
NAME = re.compile(r'(?P<season>\d{4}-\d{2})-(?P<time>\d{8}T\d{6})-(?P<digest>[0-9a-f]{20})\.json\.gz\Z')


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def unpack(data, name, season):
    """Bound decompression and validate original content/filename/raw-input hashes."""
    match = NAME.fullmatch(name)
    if not match or match['season'] != season or len(data) > MAX_ARCHIVE_BYTES:
        raise ValueError('Invalid forecast archive identity or size')
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as handle:
        raw = handle.read(MAX_ARCHIVE_BYTES + 1)
    if len(raw) > MAX_ARCHIVE_BYTES:
        raise ValueError('Forecast archive exceeds decompression limit')
    digest = hashlib.sha256(raw).hexdigest()
    if not digest.startswith(match['digest']):
        raise ValueError('Forecast archive SHA-256 mismatch')
    payload = json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Nonfinite JSON')))
    # Re-encoding also rejects nonfinite numeric overflow in valid JSON syntax.
    encoded(payload)
    if payload['schema'] != REVISION or payload['season'] != season:
        raise ValueError('Unsupported forecast archive schema or season')
    if instant(payload['as_of_utc']).strftime('%Y%m%dT%H%M%S') != match['time']:
        raise ValueError('Forecast archive timestamp mismatch')
    if hashlib.sha256(payload['raw_match_csv'].encode()).hexdigest() != payload['raw_match_sha256']:
        raise ValueError('Archived match input checksum mismatch')
    if not isinstance(payload['pairs'], list) or not isinstance(payload['training_matches'], list):
        raise ValueError('Invalid archived record tables')
    return digest, raw, payload


def pair_reason(pair, payload, metadata):
    """Classify original evidence without inventing its availability time."""
    try:
        asof = instant(pair['as_of_utc'])
        cutoff = instant(pair['deadline_utc'])
        kickoff = instant(pair['kickoff_utc'])
        if not payload.get('eligible_for_scoring'):
            return 'stale_source_snapshot'
        if not metadata.get('createdTime') or not metadata.get('modifiedTime'):
            return 'unverified_storage_time'
        created, modified = instant(metadata['createdTime']), instant(metadata['modifiedTime'])
        if modified != created:
            return 'storage_file_modified'
        if created < asof or created >= min(cutoff, kickoff):
            return 'not_persisted_before_deadline'
        if asof != instant(payload['as_of_utc']) or pair['fingerprint'] != payload['fingerprint']:
            return 'archive_pair_identity_mismatch'
        expected = horizon((cutoff-asof).total_seconds()/86400)
        if not expected:
            return 'outside_supported_horizons'
        if pair.get('horizon') != expected:
            return 'invalid_original_horizon'
        if not all(valid_prediction(pair.get(name)) for name in ('base','new')):
            return 'invalid_original_prediction'
        fixtures = {f['id']:f for f in payload['official_fixtures']}
        events = {e['id']:e for e in payload['official_bootstrap']['events']}
        f = fixtures[pair['fixture_id']]
        if (f.get('finished') or f.get('started') or f['event'] != pair['gameweek']
                or f['team_h'] != pair['home_team_id'] or f['team_a'] != pair['away_team_id']
                or instant(f['kickoff_time']) != kickoff
                or instant(events[f['event']]['deadline_time']) != cutoff or asof >= min(cutoff,kickoff)):
            return 'invalid_original_fixture_identity'
        return None
    except (KeyError, TypeError, ValueError, OverflowError):
        return 'malformed_original_evidence'


class History:
    """Append-first SQLite index; safe to discard and recover from original archives."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.execute('PRAGMA foreign_keys=ON')
        if self.db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            self.db.close()
            raise ValueError('Historical database integrity check failed; restore to a new path')
        if self.db.execute('PRAGMA user_version').fetchone()[0] not in (0,1):
            self.db.close()
            raise ValueError('Unsupported historical database schema version')
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS archives (
                digest TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL,
                season TEXT NOT NULL, metadata BLOB NOT NULL, payload BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS labels (
                digest TEXT PRIMARY KEY, payload BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS observations (
                archive_digest TEXT REFERENCES archives(digest),
                label_digest TEXT REFERENCES labels(digest),
                PRIMARY KEY(archive_digest,label_digest));
        ''')
        self.db.execute('PRAGMA user_version=1')

    def close(self):
        self.db.close()

    def ingest(self, data, metadata, season):
        name = metadata['name']
        if hashlib.md5(data).hexdigest() != metadata.get('md5Checksum'):
            raise ValueError('Stored forecast archive MD5 mismatch')
        digest, raw, payload = unpack(data,name,season)
        receipt = {k:metadata.get(k) for k in ('id','name','createdTime','modifiedTime','md5Checksum','size')}
        receipt_raw = encoded(receipt)
        old = self.db.execute('SELECT metadata,payload FROM archives WHERE digest=?',(digest,)).fetchone()
        if old:
            if old != (receipt_raw,raw):
                raise ValueError('Original archive receipt changed; existing history preserved')
            return False
        labels = []
        for row in payload['training_matches']:
            if not isinstance(row,dict) or any(k not in row for k in ('id','season','kickoff','home','away','home_goals','away_goals')):
                raise ValueError('Missing historical match label fields')
            if row['home']==row['away'] or instant(row['kickoff'])>=instant(payload['as_of_utc']):
                raise ValueError('Invalid historical match identity or future outcome')
            for field in ('home_goals','away_goals','home_xg','away_xg'):
                value=row.get(field)
                if value is None and field.endswith('_xg'):
                    continue
                if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0:
                    raise ValueError('Invalid historical match label value')
                if field.endswith('_goals') and not float(value).is_integer():
                    raise ValueError('Noninteger historical goals')
            raw_label = encoded(row)
            labels.append((hashlib.sha256(raw_label).hexdigest(),raw_label))
        with self.db:
            self.db.execute('INSERT INTO archives VALUES (?,?,?,?,?)',(digest,name,season,receipt_raw,raw))
            for label_digest, raw_label in labels:
                self.db.execute('INSERT OR IGNORE INTO labels VALUES (?,?)',(label_digest,raw_label))
                self.db.execute('INSERT INTO observations VALUES (?,?)',(digest,label_digest))
        return True

    def verified_index(self, season, confirmed_names=None):
        index = {}
        reasons = Counter()
        pairs_seen = 0
        for digest, name, raw, receipt in self.db.execute('SELECT digest,name,payload,metadata FROM archives WHERE season=? ORDER BY name',(season,)):
            if hashlib.sha256(raw).hexdigest()!=digest:
                raise ValueError('Historical database archive content hash mismatch')
            payload, metadata = json.loads(raw), json.loads(receipt)
            if metadata['name']!=name or not NAME.fullmatch(name) or not digest.startswith(NAME.fullmatch(name)['digest']):
                raise ValueError('Historical database archive identity mismatch')
            accepted = []
            for pair in payload['pairs']:
                pairs_seen += 1
                reason = ('original_not_confirmed_in_current_drive_listing'
                          if confirmed_names is not None and name not in confirmed_names
                          else pair_reason(pair,payload,metadata))
                if reason:
                    reasons[reason] += 1
                else:
                    accepted.append(pair)
            index = advance({'paired_forecast_index':index},accepted)
        return index, {'original_pair_observations':pairs_seen, 'verified_index_entries':len(index),
                       'quarantined_pair_observations':dict(sorted(reasons.items()))}

    def verified_single_index(self, season, confirmed_names, expected_fingerprint):
        """Recover actual single-model snapshots from verified immutable storage."""
        index = {}
        for digest, name, raw, receipt in self.db.execute('SELECT digest,name,payload,metadata FROM archives WHERE season=? ORDER BY name',(season,)):
            if name not in confirmed_names:
                continue
            if hashlib.sha256(raw).hexdigest()!=digest:
                raise ValueError('Historical database archive content hash mismatch')
            payload, meta = json.loads(raw), json.loads(receipt)
            if (payload.get('selected') != 'baseline' or not payload.get('eligible_for_scoring')
                    or payload.get('fingerprint') != expected_fingerprint):
                continue
            try:
                created, modified = instant(meta['createdTime']), instant(meta['modifiedTime'])
                asof = instant(payload['as_of_utc'])
                if modified != created or created < asof:
                    continue
                games = {str(f['id']):f for f in payload['official_fixtures']}
                events = {e['id']:e for e in payload['official_bootstrap']['events']}
            except (KeyError, ValueError, TypeError):
                continue
            for fid, entry in payload.get('single_forecasts',{}).items():
                try:
                    f = games[fid]
                    cutoff, kickoff = instant(entry['deadline_utc']), instant(entry['kickoff_utc'])
                    p = entry['prediction']
                    required = ('home_xg','away_xg','home_cs','away_cs','home_win','away_win','draw','home_expected_points','away_expected_points')
                    valid = (entry['production_model']=='baseline' and instant(entry['as_of_utc'])==asof
                        and asof <= created < min(cutoff,kickoff) and not f.get('started') and not f.get('finished')
                        and entry['gameweek']==f['event'] and entry['home_team_id']==f['team_h']
                        and entry['away_team_id']==f['team_a'] and instant(f['kickoff_time'])==kickoff
                        and instant(events[f['event']]['deadline_time'])==cutoff
                        and all(type(p[k]) in (float,int) and math.isfinite(p[k]) and p[k]>=0 for k in required)
                        and all(p[k]<=1 for k in ('home_cs','away_cs','home_win','away_win','draw'))
                        and abs(p['home_win']+p['away_win']+p['draw']-1)<1e-8
                        and all(abs(p[side+'_expected_points']-(3*p[side+'_win']+p['draw']))<1e-8 for side in ('home','away')))
                    if not valid:
                        continue
                    previous=index.get(fid)
                    if not previous or asof>instant(previous['as_of_utc']):
                        index[fid]={**entry,'verified_storage_time':created.isoformat(),
                                    'official_home_fdr':f.get('team_h_difficulty'),
                                    'official_away_fdr':f.get('team_a_difficulty')}
                except (KeyError, ValueError, TypeError, OverflowError):
                    continue
        return index

    def report(self, season, confirmed_names=None):
        _, verification = self.verified_index(season, confirmed_names)
        labels = []
        for digest, raw in self.db.execute('SELECT digest,payload FROM labels'):
            if hashlib.sha256(raw).hexdigest()!=digest:
                raise ValueError('Historical database label content hash mismatch')
            labels.append(json.loads(raw))
        dates = [r['kickoff'] for r in labels if r.get('kickoff')]
        seasons = Counter(str(r.get('season','unknown')) for r in labels)
        return {'schema_version':1,'integrity_check':self.db.execute('PRAGMA integrity_check').fetchone()[0],
                'archives':self.db.execute('SELECT count(*) FROM archives').fetchone()[0],
                'distinct_match_label_versions':len(labels),'match_label_seasons':dict(seasons),
                'distinct_matches':len({(r['season'],r['id']) for r in labels}),
                'min_match_date':min(dates) if dates else None,'max_match_date':max(dates) if dates else None,
                'retention':'original run archives; rebuildable database; no original forecasts reconstructed',
                'receipt_verification': ('current_drive_reconciliation' if confirmed_names is not None else 'operator_attested_offline_receipts'),
                'new_external_data_imports':0,'historical_expansion_status':'BLOCKED: unresolved upstream usage permissions',
                **verification}


def write_immutable(path, data):
    """Publish a fully written file atomically without replacing existing bytes."""
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError('Original local archive or receipt changed')
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        tmp = Path(handle.name)
        try:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            try:
                os.link(tmp, path)
            except FileExistsError:
                if path.read_bytes() != data:
                    raise ValueError('Original local archive or receipt changed')
        finally:
            tmp.unlink(missing_ok=True)


def reconcile(drive, cache, season, *, single_fingerprint=None):
    """Recover missing cache from the existing evidence folder; never alter originals."""
    from .drive import Drive
    history = History(cache/'history'/'history.sqlite3')
    try:
        parent = drive.find(drive.root,'FORECAST-EVIDENCE')
        folder = drive.find(parent['id'],season) if parent else None
        confirmed_names = set()
        unmarked = 0
        if folder:
            for metadata in drive.evidence_files(folder['id']):
                if not NAME.fullmatch(metadata['name']):
                    continue
                # Drive appProperties are private to the requesting OAuth application.
                # A folder writer without that application cannot supply its marker.
                if any((metadata.get('appProperties') or {}).get(k) != v for k,v in Drive.marker.items()):
                    unmarked += 1
                    continue
                local = cache/'evidence-archive'/metadata['name']
                if local.exists():
                    data = local.read_bytes()
                else:
                    data = drive.evidence_bytes(metadata)
                history.ingest(data,metadata,season)
                write_immutable(local, data)
                receipt=local.with_suffix(local.suffix+'.metadata.json')
                receipt_data=encoded({k:metadata.get(k) for k in ('id','name','createdTime','modifiedTime','md5Checksum','size')})
                write_immutable(receipt, receipt_data)
                confirmed_names.add(metadata['name'])
        index, _ = history.verified_index(season, confirmed_names)
        report = history.report(season, confirmed_names)
        report['unmarked_remote_archives'] = unmarked
        report['producer_scope'] = 'existing private Drive application marker; not cryptographic model attestation'
        if single_fingerprint is not None:
            single = history.verified_single_index(season, confirmed_names, single_fingerprint)
            report['verified_single_forecasts'] = len(single)
            return index, report, single
        return index, report
    finally:
        history.close()


def unverified_state_entries(previous_index, verified_index):
    """Count both missing keys and changed records, not merely key differences."""
    return sum(key not in verified_index or verified_index[key] != record
               for key, record in previous_index.items())


def reproduce(rows, config):
    """Metrics from stored prediction rows, never predictions rebuilt after the match."""
    from .backtest import metrics
    if not rows or len({r['fixture_id'] for r in rows}) != len(rows):
        raise ValueError('Empty or duplicated historical evaluation fixtures')
    return {'fixtures':len(rows),'team_observations':2*len(rows),
            'gameweeks':len({r['gameweek'] for r in rows}),
            'baseline':metrics(rows,'base_',config),'challenger':metrics(rows,'new_',config)}


def main():
    """Offline restore into a new database, using original files and receipts."""
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archives', type=Path, required=True)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--season', required=True)
    args = parser.parse_args()
    if args.database.exists():
        parser.error('Restore requires a new database path; existing history is preserved')
    paths = sorted(args.archives.glob(f'{args.season}-*.json.gz'))
    if not paths:
        parser.error('No original archives found')
    history = History(args.database)
    try:
        for path in paths:
            metadata = json.loads(path.with_suffix(path.suffix+'.metadata.json').read_text())
            if metadata['name'] != path.name:
                raise ValueError('Archive receipt filename mismatch')
            history.ingest(path.read_bytes(),metadata,args.season)
        print(json.dumps(history.report(args.season),indent=2))
    finally:
        history.close()


if __name__ == '__main__':
    main()
