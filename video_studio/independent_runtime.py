"""Run the copied VORTEX selected math locally, with fresh raw observations only."""
from datetime import datetime, timezone, timedelta
from hashlib import sha1, sha256
from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import tempfile
import time

ENGINE_REVISION = 'd4cce5e30c7f7afa3b63a343ec17bca4a5dad1f8'
MODEL_ID = 'VORTEX-V3-LIVE-ROLE-VERIFIED-DEFCON'
RAW_PROVIDER = 'https://github.com/olbauday/FPL-Core-Insights.git'
LOCAL_SCOPE = 'verified_local_calculation_no_model_promotion'


def git_blob(data):
    return sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()


def verify_engine(directory):
    directory = Path(directory).resolve()
    manifest = json.loads((directory/'SOURCE_MANIFEST.json').read_bytes())
    if manifest['source_commit'] != ENGINE_REVISION or not manifest['files']:
        raise ValueError('Unexpected copied engine revision')
    for name, digest in manifest['files'].items():
        path = Path(name)
        if path.is_absolute() or '..' in path.parts or not name.startswith('fpl_vortex_core/'):
            raise ValueError('Invalid copied engine path')
        if git_blob((directory/path).read_bytes()) != digest:
            raise ValueError('Copied engine checksum mismatch: '+name)
    return manifest


def _git(root, *args, input_text=None, timeout=240):
    run = subprocess.run(['git','-C',str(root),*args],input=input_text,text=True,
                         capture_output=True,timeout=timeout,env={**os.environ,'GIT_TERMINAL_PROMPT':'0'})
    if run.returncode:
        raise RuntimeError('Raw observation Git copy failed: '+args[0]+' ('+run.stderr[-240:].strip()+')')
    return run.stdout.strip()


def copy_raw_observations(destination, season):
    """Copy the same provider's raw CSV inputs into a clean local sparse checkout.

    No external forecasting package, notebook, model, or published forecasts are used.
    Refresh this working copy for each forecast. No writes to the provider.
    """
    if not re.fullmatch(r'20\d{2}-\d{2}', season):
        raise ValueError('Invalid official season')
    year=int(season[:4])
    if int(season[-2:]) != (year+1)%100:
        raise ValueError('Invalid season suffix')
    destination=Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(destination)
    curr=f'/data/{year}-{year+1}'
    prev=f'/data/{year-1}-{year}'
    patterns=[prev+'/teams.csv',prev+'/By Tournament/Premier League/GW*/matches.csv',
              curr+'/players.csv']+[curr+'/By Gameweek/GW*/'+f for f in ('matches.csv','playermatchstats.csv','shots.csv')]
    for attempt in range(3):
        try:
            _git(destination.parent,'clone','--depth','1','--filter=blob:none','--no-checkout','--no-tags','--single-branch','--branch','main',RAW_PROVIDER,str(destination),timeout=300)
            _git(destination,'sparse-checkout','set','--no-cone','--stdin',input_text='\n'.join(patterns)+'\n')
            _git(destination,'checkout','--detach','HEAD',timeout=300)
            commit=_git(destination,'rev-parse','HEAD')
            if not re.fullmatch(r'[0-9a-f]{40}',commit) or _git(destination,'status','--porcelain'):
                raise ValueError('Raw observation snapshot is not a clean revision')
            return commit
        except (RuntimeError,subprocess.TimeoutExpired):
            if destination.exists():shutil.rmtree(destination)
            if attempt==2:raise
            time.sleep(2**attempt)


def read_local_edition(raw, provider_commit, target_gw, season, *, now=None):
    if len(raw)>256*1024*1024:
        raise ValueError('Oversized local forecast')
    doc=json.loads(raw,parse_constant=lambda x: (_ for _ in ()).throw(ValueError('Nonfinite forecast JSON')))
    m,t=doc['metadata'],doc['tables']
    stamp=lambda x:datetime.fromisoformat(x.replace('Z','+00:00'))
    now=now or datetime.now(timezone.utc)
    if (m['scope']!='fresh_draft_forecast_no_model_promotion' or m['provider_commit']!=provider_commit
            or m['season']!=season or m['start_gameweek']!=target_gw or m['through_gameweek']!=38
            or m['selected_math']['player_forecast']!=MODEL_ID
            or not timedelta(0)<=now-stamp(m['calculated_at'])<=timedelta(minutes=45)
            or now>=stamp(m['target_deadline'])):
        raise ValueError('Local calculation identity, timing or selected model mismatch')
    if set(t)!={'player_fixture','player_gameweek','player_horizon','team_fixture'} or not t['player_fixture'] or not t['team_fixture']:
        raise ValueError('Incomplete local calculation')
    digest=sha256(raw).hexdigest()
    receipt=dict(schema_version=1,forecast_sha256=digest,engine_commit=ENGINE_REVISION,
                 run_id='local-'+digest[:20],run_attempt='1',provider_commit=provider_commit,
                 season=m['season'],start_gameweek=target_gw,through_gameweek=38,
                 calculated_at=m['calculated_at'],target_deadline=m['target_deadline'],
                 source_sha256=m['official_source_sha256'],selected_math=m['selected_math'],
                 rows={k:len(v) for k,v in t.items()},scope=LOCAL_SCOPE,forecast_recomputed=True)
    return receipt,raw,{'engine_commit':ENGINE_REVISION,'provider_commit':provider_commit,'source_mode':'local_calculation'}


def calculate_local_forecast(engine_dir, target_gw, season, *, provider_root=None, python_executable=None):
    """Copy observations and calculate with the vendored original entry point in an isolated process."""
    import sys
    engine_dir=Path(engine_dir).resolve()
    verify_engine(engine_dir)
    with tempfile.TemporaryDirectory(prefix='vortex-local-math-') as td:
        work=Path(td)
        if provider_root is None:
            provider=work/'observations'
            commit=copy_raw_observations(provider,season)
        else:
            provider=Path(provider_root).resolve()
            commit=_git(provider,'rev-parse','HEAD')
            if not re.fullmatch(r'[0-9a-f]{40}',commit) or _git(provider,'status','--porcelain'):
                raise ValueError('Provided raw observation snapshot is not a clean revision')
        output=work/'forecast.json'
        env={**os.environ,'PYTHONPATH':str(engine_dir),'PYTHONNOUSERSITE':'1','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1'}
        command=[python_executable or sys.executable,'-m','fpl_vortex_core.publishing.current_predictions',
                 '--core-root',str(provider),'--target-gw',str(target_gw),'--budget-tenths','1000',
                 '--wildcard-weeks','10','--output',str(output)]
        run=subprocess.run(command,cwd=work,env=env,capture_output=True,text=True,timeout=1500)
        if run.returncode or not output.is_file():
            raise RuntimeError('Local VORTEX calculation failed: '+(run.stderr or run.stdout)[-1800:])
        return read_local_edition(output.read_bytes(),commit,target_gw,season)
