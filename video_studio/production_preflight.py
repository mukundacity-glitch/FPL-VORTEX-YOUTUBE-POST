"""Native repository-rendered player PNGs and an explicit production readiness gate.

No generated images, no upload, and no success claim for a missing MP4.
"""
import argparse
import hashlib
import json
from pathlib import Path
from video_studio.master_player_card import draw_master_card
from vortex.day1_club_palette import club_colour


def checked_asset(record):
    path=Path(record['path'])
    if hashlib.sha256(path.read_bytes()).hexdigest()!=record['sha256']:
        raise ValueError('Official image changed after staging')
    return path


def approved_font(design, filename):
    design=Path(design)
    manifest=json.loads((design/'fonts.json').read_bytes())
    entry=next(e for e in manifest['fonts'] if e['file']==filename)
    candidates=[design/filename,design/'fonts'/filename]
    found=[p for p in candidates if p.is_file()]
    if len(found)!=1:
        raise ValueError('Approved font not found or ambiguous')
    data=found[0].read_bytes()
    if hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()!=entry['git_blob']:
        raise ValueError('Approved font blob mismatch')
    return found[0]


def render_player_previews(bindings, episode, directory, design, logo):
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=False)
    assets=bindings['official_assets']
    if assets['generated_assets'] is not False:
        raise ValueError('Generated player assets prohibited')
    name_font=approved_font(design,'barlowcondensed/BarlowCondensed-Bold.ttf')
    body_font=approved_font(design,'barlow/Barlow-SemiBold.ttf')
    opponent_crests={int(k):checked_asset(v) for k,v in assets['crests'].items()}
    cards={}
    for scene in bindings['scenes']:
        for row in scene['player_cards']:
            pid=str(row['player_id'])
            if pid in cards:
                continue
            asset=assets['players'][pid]
            if (asset['player_id'],asset['player_code'],asset['team_id'],asset['club_code'])!=(row['player_id'],row['player_code'],row['team_id'],row['club_code']):
                raise ValueError('Player preview asset identity mismatch')
            # This image remains a draft for visual kit inspection. The club
            # crest is roster-bound; the CDN portrait may lag a real transfer.
            image=draw_master_card(row,profile=episode['render_profile']['name'],
                    portrait=checked_asset(asset['portrait']),crest=checked_asset(asset['crest']),
                    logo=logo,opponent_crests=opponent_crests,name_font=name_font,
                    body_font=body_font,club_color=club_colour(asset['club']),
                    club_abbreviation=asset['club'],elapsed=20.,observed=row.get('observed'))
            path=directory/f'player-{pid}.png'
            image.save(path,format='PNG')
            cards[pid]={'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                        'size':list(image.size),'kit_visual_status':asset['kit_visual_status']}
    return cards


def blockers(bindings, episode):
    out=[]
    if any(s['unbound_sources'] for s in bindings['scenes']):
        out.append('Required verified scene reports missing')
    if any(s['missing_player_ids'] or s['ambiguous_players'] for s in bindings['scenes']):
        out.append('Unresolved player identities')
    if episode.get('unresolved_sections'):
        out.append('Manual animation and timing cues not fully executed')
    if any(s['player_cards'] for s in bindings['scenes']):
        out.append('Actual player kit visual approval pending')
    # Never misrepresent preparation or PNG previews as a rendered episode.
    out.extend(['Full narrated scene assembly not yet connected',
                'Final video QA and private YouTube upload not yet connected'])
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--episode',type=Path,required=True)
    p.add_argument('--bindings',type=Path,required=True)
    p.add_argument('--directory',type=Path,required=True)
    p.add_argument('--design',type=Path,required=True)
    p.add_argument('--logo',type=Path,required=True)
    a=p.parse_args()
    episode=json.loads(a.episode.read_bytes())
    bindings=json.loads(a.bindings.read_bytes())
    try:
        cards=render_player_previews(bindings,episode,a.directory,a.design,a.logo)
        reasons=blockers(bindings,episode)
    except (ValueError,KeyError,OSError,StopIteration,TypeError):
        raise SystemExit('Studio official-asset preview failed; no publication attempted.') from None
    print(f'Rendered {len(cards)} native player card PNG previews in temporary workspace.')
    for reason in reasons:
        print('Production blocker: '+reason)
    if episode['render_profile']['name']=='final' and reasons:
        raise SystemExit('Final production blocked: no complete verified MP4 or private upload.')


if __name__=='__main__':
    main()
