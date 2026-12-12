"""Research acceptance gates and production-artifact inspection, without publishing."""
from __future__ import annotations

import hashlib
import json
import math
from datetime import timedelta
from pathlib import PurePosixPath
from zipfile import ZipFile

from .temporal import instant


def freeze_spec(candidate, config, registered_at, validation_start):
    """Create a canonical preregistration fingerprint before a holdout starts."""
    registered=instant(registered_at); start=instant(validation_start)
    if registered>=start or not isinstance(candidate,str) or not candidate:
        raise ValueError('Candidate must be registered before the holdout')
    spec={'candidate':candidate,'config':config,'registered_at_utc':registered.isoformat(),
          'validation_start_utc':start.isoformat()}
    spec['sha256']=hashlib.sha256(json.dumps(spec,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    return spec


def holdout_rows(rows, spec, *, required_source):
    """Select immutable original observations, not reconstructed development predictions.

    This contract does not verify the provider receipt itself. Supply only rows
    admitted by an independently authenticated evidence reader.
    """
    original=dict(spec);digest=original.pop('sha256',None)
    expected=hashlib.sha256(json.dumps(original,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    if digest!=expected or instant(spec['registered_at_utc'])>=instant(spec['validation_start_utc']):
        raise ValueError('Changed or invalid preregistration')
    start=instant(spec['validation_start_utc'])
    admitted=[]; seen=set()
    for row in rows:
        if (row.get('source')!=required_source or row.get('spec_sha256')!=digest
                or row.get('original_provider_confirmed') is not True or row.get('reconstructed') is not False):
            continue
        asof=instant(row['forecast_at_utc']);stored=instant(row['persisted_at_utc'])
        cutoff=instant(row['deadline_utc']);kickoff=instant(row['kickoff_utc'])
        observed=instant(row['outcome_available_at_utc'])
        if not start<=asof<=stored<min(cutoff,kickoff) or observed<kickoff+timedelta(hours=3):
            continue
        key=(row['fixture_id'],row['horizon'])
        if key in seen:
            raise ValueError('Repeated holdout fixture/horizon; preselect one original pair')
        seen.add(key);admitted.append(row)
    return admitted


def research_decision(replay, forward, config, *, data_permissions_verified=False,
                      protected_outputs_verified=False, independent_registration_verified=False):
    """Fail closed and retain the incumbent; never promote from this research module.

    Existing live paired gate is authoritative, with both required horizons.
    Candidate-specific future runs still require integration into that gate.
    """
    gate=config['backtest']
    reasons=[]
    if not data_permissions_verified:reasons.append('source usage permissions not verified')
    if not protected_outputs_verified:reasons.append('protected output regression not verified')
    if not independent_registration_verified:reasons.append('independent holdout preregistration not verified')
    if not replay.get('selection_passed'):reasons.append('reconstructed replay gate failed')
    if not forward.get('promotion_passed'):reasons.append('actual paired forward gate failed')
    for horizon in ('0-2d','2-7d'):
        h=forward.get('horizons',{}).get(horizon,{})
        base=h.get('baseline',{}); new=h.get('challenger',{})
        values=[h.get('relative_gain'),h.get('interval',{}).get('lower'),
                base.get('goals_rmse'),new.get('goals_rmse'),base.get('cs_brier'),new.get('cs_brier')]
        valid=all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in values)
        if (not valid or h.get('passed') is not True or h.get('fixtures',0)<gate['selection_min_fixtures']
                or h.get('gameweeks',0)<10 or values[0]<gate['selection_min_relative_gain'] or values[1]<=0
                or values[3]>values[2]+gate['goal_rmse_tolerance'] or values[5]>values[4]):
            reasons.append(horizon+' evidence threshold not satisfied')
    return {'production_model':'incumbent','eligible_for_separate_integration_review':not reasons,
            'production_promotion_allowed':False,'blockers':reasons}


def audit_artifact(path):
    """Validate an actual zipped output generation without extracting untrusted paths."""
    from PIL import Image
    import io
    with ZipFile(path) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or any(PurePosixPath(n).name!=n for n in names):
            raise ValueError('Unexpected artifact path or duplicate entry')
        if sum(i.file_size for i in z.infolist())>256*1024*1024:
            raise ValueError('Artifact exceeds inspection budget')
        manifest=json.loads(z.read('manifest.json'))
        publication=json.loads(z.read('publication.json'))
        summary=json.loads(z.read('run_summary.json'))
        mismatch=[]
        for name,expected in manifest['sha256'].items():
            if name not in names or hashlib.sha256(z.read(name)).hexdigest()!=expected:
                mismatch.append(name)
        receipt_mismatch=[]
        receipt_names=set()
        for row in publication['files']:
            name=row['name']
            if name in receipt_names:raise ValueError('Duplicate publication filename')
            receipt_names.add(name)
            if name not in names or hashlib.md5(z.read(name)).hexdigest()!=row.get('md5Checksum'):
                receipt_mismatch.append(name)
        contract = publication.get('delivery_contract')
        planning = contract in ('planning-v1', 'original-boards-v2', 'elite-boards-v3')
        if planning:
            from .planning import VIEWS
            from .display_windows import STEMS
            required = set(STEMS) if contract == 'elite-boards-v3' else {'01-full-season','02-rolling-8','03-all-competitions'} if contract == 'original-boards-v2' else {slug for slug, *_ in VIEWS}
            state = publication.get('internal_state', {})
            if state.get('name') != f"state-{manifest['season']}.json" or hashlib.md5(z.read('state.json')).hexdigest() != state.get('md5Checksum'):
                receipt_mismatch.append('internal state')
        else:
            required={'01-full-season','02-rolling-8','03-all-competitions'}
        boards={n[:-4] for n in names if n.startswith(('01-','02-','03-')) and n.endswith('.png')}
        html={n[:-5] for n in names if n.startswith(('01-','02-','03-')) and n.endswith('.html')}
        sizes={}
        for stem in sorted(boards):
            with Image.open(io.BytesIO(z.read(stem+'.png'))) as im:
                im.load(); sizes[stem]=list(im.size)
        critical=({'manifest.json','run_summary.json','state.json','FPL-FDR.xlsx','forecasts.json'}
                  | {s+ext for s in required for ext in ('.png','.html')})
        expected_receipts = ({s+ext for s in required for ext in (('.png','.html','-caption.txt') if contract == 'elite-boards-v3' else ('.png','.html','-caption.txt','-hashtags.txt'))}
                             if planning else critical)
        if planning:
            receipt_mismatch.extend(sorted(receipt_names-expected_receipts))
            critical |= expected_receipts
        missing_receipts=sorted(expected_receipts-receipt_names)
        missing_manifest=sorted((critical-{'manifest.json','run_summary.json'})-set(manifest['sha256']))
        if manifest['season']!=publication['season'] or summary['season']!=manifest['season']:
            raise ValueError('Season mismatch')
        passed=(not mismatch and not receipt_mismatch and not missing_receipts and not missing_manifest
                and boards==html==required and all(v==[7680,4320] for v in sizes.values())
                and summary['status']=='delivered' and summary['images']==summary['html_views']==3
                and not summary['errors'])
        return {'passed':passed,'manifest_checked':len(manifest['sha256']),
                'receipt_checked':len(receipt_names),'sha256_mismatches':mismatch,'md5_mismatches':receipt_mismatch,
                'missing_receipts':missing_receipts,'missing_manifest':missing_manifest,'board_sizes':sizes,
                'limitation':'Artifact audit; not independent provider readback or visual approval.'}
