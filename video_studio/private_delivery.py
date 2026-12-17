"""Upload a Studio review draft or independently reviewed final MP4 as private only.

Separate namespace from every scheduled YouTube series. No public/unlisted
fallback or automatic publishing. A durable intent journal prevents duplicate
inserts after an ambiguous API response.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

from video_studio.media_packager import probe,stream,duration,run
from video_studio.release_contract import require_release,review_identity,digest_json
from video_studio.episode_video import renderer_revision
from vortex.youtube_private_upload import (_youtube_service,_verify_channel,
    _find_existing_gameweek_video,_insert_private_video,_official_season_identity)
from xg_defcon_pipeline import _verify_private_draft

SECRET='STUDIO_UPLOAD_JOURNAL'


def checked_narration_receipt(receipt,episode,*,final=False):
    if receipt.get('renderer_revision')!=renderer_revision():
        raise ValueError('Render receipt belongs to a different Studio implementation')
    if [s['section'] for s in receipt['scenes']]!=episode['script_order']:
        raise ValueError('Scene receipt is incomplete or out of order')
    for scene in receipt['scenes']:
        expected=hashlib.sha256(episode['sections'][scene['section']]['script'].encode('utf-8')).hexdigest()
        if scene.get('source_narration_sha256')!=expected or not all(
            re.fullmatch(r'[0-9a-f]{64}',str(scene.get(k,'')))
            for k in ('tts_input_sha256','tts_boundaries_sha256','audio_sha256')):
            raise ValueError('Narration trace incomplete or mismatched')
        boundary=scene.get('boundary_audit',{})
        if boundary.get('ordered_boundaries') is not True or (final and
                boundary.get('exact_normalized_text_match') is not True):
            raise ValueError('Narration word-boundary evidence incomplete')


def checked_final(path,receipt,episode,bindings,approval):
    require_release(episode,bindings,approval)
    if receipt['status']!='final_rendered_not_published' or receipt['identity']!=review_identity(episode,bindings):
        raise ValueError('Final render receipt does not match reviewed episode')
    checked_narration_receipt(receipt,episode,final=True)
    with Path(path).open('rb') as handle:
        digest=hashlib.file_digest(handle,'sha256').hexdigest()
    if digest!=receipt['sha256']:raise ValueError('Final video changed after validation')
    info=probe(path);v=stream(info,'video');a=stream(info,'audio')
    if (v['width'],v['height'],v['avg_frame_rate'])!=(3840,2160,'30/1') or not a or duration(info)<=0:
        raise ValueError('Final native video/audio profile mismatch')
    run('ffmpeg','-nostdin','-v','error','-xerror','-i',str(path),'-f','null','-')
    return digest


def checked_draft(path,receipt,episode,bindings):
    """A draft is a private review copy, never final release approval."""
    if episode['render_profile']['name']!='draft':
        raise ValueError('Draft review requires the draft profile')
    if receipt['status']!='draft_rendered_not_published' or receipt['identity']!=review_identity(episode,bindings):
        raise ValueError('Draft render receipt does not match episode')
    if [s['section'] for s in receipt['scenes']]!=episode['script_order']:
        raise ValueError('Draft scene receipt is incomplete or out of order')
    checked_narration_receipt(receipt,episode)
    with Path(path).open('rb') as handle:
        digest=hashlib.file_digest(handle,'sha256').hexdigest()
    if digest!=receipt['sha256']:
        raise ValueError('Draft video changed after validation')
    info=probe(path);v=stream(info,'video');a=stream(info,'audio')
    if not v or (v['width'],v['height'],v['avg_frame_rate'])!=(854,480,'10/1') or not a or duration(info)<=0:
        raise ValueError('Draft native video/audio profile mismatch')
    run('ffmpeg','-nostdin','-v','error','-xerror','-i',str(path),'-f','null','-')
    return digest


def save_journal(journal):
    token=os.environ.get('STUDIO_SAVE_TOKEN','')
    if not token:raise RuntimeError('Existing Studio save token required for durable upload intent')
    data=json.dumps(journal,sort_keys=True,separators=(',',':')).encode()
    if len(data)>48*1024:raise RuntimeError('Studio upload journal exceeds safe capacity; preserve prior records')
    p=subprocess.run(['gh','secret','set',SECRET,'--repo',os.environ['GITHUB_REPOSITORY']],
        input=data,capture_output=True,check=False,timeout=60,
        env={**os.environ,'GH_TOKEN':token})
    if p.returncode:raise RuntimeError('Studio upload intent could not be persisted')


def delivery_package(path,episode,season,marker,*,draft_review=False):
    """SEO metadata from known scene types only, never private script or manager ID."""
    gw=int(episode['target_gameweek'])
    sections=set(episode['script_order'])
    topics={
        'intro_brief':'Transfer decisions and players to buy or sell',
        'review':'Gameweek review and lessons for your mini-league',
        'team_stats':'Premier League team form and underlying statistics',
        'xg':'Expected goals (xG) and attacking potential',
        'defcon':'Defensive contribution (DEFCON) and points potential',
        'game_state':'Game state and match context',
        'opponent_exploit':'Opponent weaknesses and fixture opportunities',
        'ownership':'Ownership and differential opportunities',
        'next6_xpts':'Expected points over the next six gameweeks',
        'chip_strategy':'Wildcard and Free Hit strategy',
    }
    selected=[label for section,label in topics.items() if section in sections]
    title=f'FPL GW{gw} | Transfer Tips, Rank-Climbing Strategy & Analysis | FPL VORTEX'
    if draft_review:
        title=f'FPL GW{gw} | Transfer Tips & Rank-Climbing Strategy | DRAFT REVIEW'
    description=[
        f'Ready to climb the ranks and challenge for your mini-league title? Join FPL VORTEX for Fantasy Premier League Gameweek {gw} analysis.',
        'Make smarter decisions using football statistics and model projections — not just the latest hype.',
    ]
    if selected:
        description+=['Inside this episode:']+['• '+label for label in selected]
    description+=['Which move are you considering for this gameweek? Subscribe to FPL VORTEX for more data-driven FPL insights.',
                  f'Premier League season: {season}. Projections are estimates, not guarantees.']
    if draft_review:
        description.insert(0,'PRIVATE DRAFT REVIEW — 480p. Data, visual and narration review pending. Not approved for publication.')
    description+=['#FPL #FantasyPremierLeague #FPLTips #FPLVortex #PremierLeague '+f'#FPLGW{gw}']
    tags=['FPL','Fantasy Premier League','FPL Vortex',f'FPL GW{gw}',f'Fantasy Premier League Gameweek {gw}',
          'FPL tips','FPL strategy','Premier League',marker]
    optional={'intro_brief':['FPL transfers','FPL buy sell'],'xg':['expected goals','xG'],
              'defcon':['DEFCON'],'ownership':['FPL differentials'],'next6_xpts':['FPL expected points'],
              'chip_strategy':['FPL wildcard','FPL free hit']}
    for section,values in optional.items():
        if section in sections:
            tags.extend(values)
    # YouTube counts commas and implicit quotes around multiword tags.
    while sum(len(t)+1+(2 if ' ' in t else 0) for t in tags)>500:
        tags.pop()
    return {'metadata':{'title':title,'description':'\n\n'.join(description),'category_id':'17','language':'en-GB'},
            'upload_tags':tags,'video_path':Path(path)}


def upload(path,receipt,episode,bindings,approval,journal,*,service=_youtube_service,
           verify_channel=_verify_channel,find=_find_existing_gameweek_video,
           insert=_insert_private_video,confirm=_verify_private_draft,
           persist=save_journal,season_lookup=_official_season_identity,draft_review=False):
    if draft_review:
        checked_draft(path,receipt,episode,bindings)
    else:
        checked_final(path,receipt,episode,bindings,approval)
    gw=episode['target_gameweek']
    season,season_start=season_lookup(gw)
    if str(bindings['provenance']['season']) not in (season,season[:5]+season[-2:]):
        raise ValueError('Final upload season differs from current official season')
    # Use reviewed editorial+forecast identity, not nondeterministic TTS bytes.
    key=digest_json({'kind':'draft_review','identity':receipt['identity'],
                     'renderer_revision':receipt['renderer_revision']}) if draft_review else digest_json(receipt['identity'])
    prefix='fpl-vortex-manual-studio-draft-review' if draft_review else 'fpl-vortex-manual-studio'
    marker=f'{prefix}-{season}-gw{gw:02d}-{key[:24]}'
    if not isinstance(journal,dict):raise ValueError('Invalid Studio upload journal')
    prior=journal.get(key)
    if prior and prior.get('status') not in ('started','created'):
        raise ValueError('Invalid prior Studio upload intent')
    youtube=service();channel=verify_channel(youtube)
    existing=find(youtube,marker=marker,legacy_marker=marker,season_start=season_start)
    if prior and prior['status']=='created':
        known=prior.get('video_id')
        if not re.fullmatch(r'[A-Za-z0-9_-]{11}',str(known)):raise ValueError('Invalid journal video ID')
        if existing and existing['video_id']!=known:raise RuntimeError('Studio upload identity conflict')
        existing={'video_id':known}
    if existing:
        video_id=existing['video_id']
        confirm(youtube,video_id,channel['id'],marker)
        journal[key]={'status':'created','video_id':video_id};persist(journal)
        return video_id
    if prior:raise RuntimeError('Prior upload outcome unresolved; no duplicate insert attempted')
    journal[key]={'status':'started'};persist(journal)
    package=delivery_package(path,episode,season,marker,draft_review=draft_review)
    video_id=insert(youtube,package)
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}',str(video_id)):raise RuntimeError('Upload did not return a valid video ID')
    journal[key]={'status':'created','video_id':video_id};persist(journal)
    confirm(youtube,video_id,channel['id'],marker)
    return video_id


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('episode','bindings','work'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--draft-review',action='store_true',help='Deliver a labeled private review copy, never a final release')
    a=p.parse_args()
    try:
        episode=json.loads(a.episode.read_bytes());bindings=json.loads(a.bindings.read_bytes())
        approval=json.loads(os.environ.get('STUDIO_RELEASE_APPROVAL') or 'null')
        journal=json.loads(os.environ.get(SECRET) or '{}')
        receipt=json.loads((a.work/'render-receipt.json').read_bytes())
        video_id=upload(a.work/'studio.mp4',receipt,episode,bindings,approval,journal,draft_review=a.draft_review)
    except Exception:
        raise SystemExit('Studio private delivery blocked or failed. Review the verified release and upload journal; no automatic public release.') from None
    print('Studio private upload verified on the configured YouTube channel. No subscriber notification or scheduled release.')
    label='Private draft review' if a.draft_review else 'Private final review'
    print(f'{label}: https://www.youtube.com/watch?v={video_id}')
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with Path(os.environ['GITHUB_STEP_SUMMARY']).open('a',encoding='utf-8') as summary:
            summary.write(f'## {label}\\n\\n[Open video in YouTube](https://www.youtube.com/watch?v={video_id}) — channel owner only.\\n')


if __name__=='__main__':main()
