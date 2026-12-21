"""Fail-closed release contract for Manual Studio, independent of Day 1.

Review records bind the exact script/scene plan, canonical model and official
asset bytes. A renderer or a passed unit test cannot declare editorial review.
"""
import hashlib
import json
from pathlib import Path
from video_studio.episode_boards import TITLES, scene_panels, FIELDS, ranked_rows
from video_studio.voice_runtime import VOICE_RENDER_POLICY

REVIEW_FLAGS=('script_statistics_match','scene_directions_match','player_kits_match',
              'visual_layout_passed','ryan_audio_and_timing_passed')


def digest_json(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,
        separators=(',',':'),allow_nan=False).encode('utf-8')).hexdigest()


def review_identity(episode,bindings):
    assets=bindings['official_assets']
    return {'voice_render_policy':VOICE_RENDER_POLICY,
            'episode_sha256':digest_json(episode),
            'forecast_sha256':bindings['provenance']['forecast_sha256'],
            'bindings_sha256':digest_json({
                'reports':bindings['reports'],'next6_xpts':bindings['next6_xpts'],
                'scenes':bindings['scenes'],'blocked_reports':bindings['blocked_reports']}),
            'asset_sha256':digest_json({
                'players':{str(k):{key:v[key]['sha256'] for key in ('portrait','crest','current_shirt')}
                           for k,v in assets['players'].items()},
                'crests':{str(k):v['sha256'] for k,v in assets['crests'].items()}})}


def release_blockers(episode,bindings,approval):
    problems=[]
    if episode['render_profile']['name']!='final':problems.append('Final native render profile required')
    if tuple(episode['script_order'])!=tuple(TITLES):problems.append('Complete twelve-section script required')
    plans=scene_panels(episode,bindings)
    for scene in plans:
        for panel in scene['panels']:
            if panel['type']=='unavailable':
                problems.append('Required verified scene evidence is missing')
            if panel['type']=='report' and panel['source'] in FIELDS:
                rows=ranked_rows(panel['data'])
                if not rows or any(row.get(field) is None for row in rows for field,_,_ in FIELDS[panel['source']]):
                    problems.append('Displayed report contains unavailable statistics')
            if panel['type']=='report' and panel['source']=='CHIP_STRATEGY':
                if not panel['data'].get('wildcard') or not panel['data'].get('free_hit'):
                    problems.append('Verified chip decisions missing')
    if not bindings['next6_xpts']['complete_horizon']:problems.append('Forecast horizon incomplete')
    if bindings['official_assets']['generated_assets'] is not False:problems.append('Generated player assets prohibited')
    if not isinstance(approval,dict) or approval.get('identity')!=review_identity(episode,bindings):
        problems.append('Exact episode, source and asset review not recorded')
    elif any(approval.get('checks',{}).get(key) is not True for key in REVIEW_FLAGS):
        problems.append('Editorial, kit, visual or audio review incomplete')
    return list(dict.fromkeys(problems))


def require_release(episode,bindings,approval):
    problems=release_blockers(episode,bindings,approval)
    if problems:raise ValueError('Final release blocked: '+'; '.join(problems))
