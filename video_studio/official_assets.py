"""Official-only assets for Manual Studio, bound to the live roster.

The CDN can itself retain an older kit photograph; source/identity checks do not
constitute visual kit approval. Keep the current official shirt and crest
separately identified; never substitute a legacy or generated portrait.
"""
import hashlib
import io
import json
from pathlib import Path
from urllib.request import Request, urlopen
from PIL import Image

BASE='https://resources.premierleague.com'
FPL='https://fantasy.premierleague.com'
MAX_BYTES=8*1024*1024


def identity(row, players, teams):
    player=players[row['player_id']]
    club=teams[player['team']]
    if (row['player_code'],row['team_id'],row['club_code'])!=(player['code'],player['team'],club['code']):
        raise ValueError('Player or club identity changed')
    if any(type(v) is not int or v<=0 for v in (player['id'],player['code'],club['code'])):
        raise ValueError('Invalid official asset identity')
    return player,club


def urls(player, club):
    code=player['code']; team=club['code']
    return {
        'portrait': [f'{BASE}/premierleague25/photos/players/{size}/{code}.png' for size in ('500x500','250x250')],
        'crest': [f'{BASE}/premierleague/badges/{size}/t{team}.png' for size in (100,70,50)],
        'current_shirt': [f'{FPL}/dist/img/shirts/standard/shirt_{team}-{size}.png' for size in (220,110)]
    }


def download(url):
    request=Request(url,headers={'User-Agent':'FPL-VORTEX-Studio/1.0','Accept':'image/png,image/webp,image/*'})
    with urlopen(request,timeout=15) as response:
        if response.geturl().split('/')[2] not in ('resources.premierleague.com','fantasy.premierleague.com'):
            raise ValueError('Untrusted asset redirect')
        if not response.headers.get('Content-Type','').startswith('image/'):
            raise ValueError('Not an image')
        data=response.read(MAX_BYTES+1)
    if not 300<=len(data)<=MAX_BYTES:
        raise ValueError('Invalid asset size')
    return data


def stage_image(candidates, path, *, get=download):
    path=Path(path)
    for url in candidates:
        try:
            data=get(url)
            if not 300<=len(data)<=MAX_BYTES:
                raise ValueError('Invalid asset size')
            with Image.open(io.BytesIO(data)) as im:
                if im.width*im.height>4_000_000 or min(im.size)<32:
                    raise ValueError('Invalid asset dimensions')
                im.verify()
            with Image.open(io.BytesIO(data)) as im:
                out=io.BytesIO()
                im.convert('RGBA').save(out,format='PNG')
            rendered=out.getvalue()
        except (OSError,ValueError):
            continue
        with path.open('xb') as f:
            f.write(rendered)
        return {'path':str(path),'source_url':url,
                'source_sha256':hashlib.sha256(data).hexdigest(),
                'sha256':hashlib.sha256(rendered).hexdigest()}
    raise ValueError('Required official image unavailable; no synthetic or legacy substitute')


def stage_assets(rows, bootstrap, directory, *, report_players=(), report_teams=(), get=download):
    directory=Path(directory)
    directory.mkdir(parents=True,exist_ok=False)
    players={p['id']:p for p in bootstrap['elements']}
    teams={t['id']:t for t in bootstrap['teams']}
    if len(players)!=len(bootstrap['elements']) or len(teams)!=len(bootstrap['teams']):
        raise ValueError('Duplicate official roster identity')
    assets={}; crests={}
    def crest(club_code):
        if club_code not in crests:
            candidates=[f'{BASE}/premierleague/badges/{size}/t{club_code}.png' for size in (100,70,50)]
            crests[club_code]=stage_image(candidates,directory/f'crest-{club_code}.png',get=get)
        return crests[club_code]
    for team_id in report_teams:
        crest(teams[team_id]['code'])
    hero_ids={row['player_id'] for row in rows}
    rows=list(rows)
    for pid in sorted(set(report_players)-hero_ids):
        player=players[pid];club=teams[player['team']]
        rows.append(dict(player_id=pid,player_code=player['code'],team_id=club['id'],club_code=club['code'],weeks=[]))
    for row in rows:
        player,club=identity(row,players,teams)
        pid=player['id']
        if pid in assets:
            continue
        source=urls(player,club)
        record={'player_id':pid,'player_code':player['code'],'team_id':club['id'],
                'club_code':club['code'],'club':club['short_name'],
                'portrait':stage_image(source['portrait'],directory/f'player-{pid}-{club["code"]}.png',get=get),
                'crest':crest(club['code']),
                'current_shirt':stage_image(source['current_shirt'],directory/f'shirt-{pid}-{club["code"]}.png',get=get),
                'kit_visual_status':'requires_visual_review'}
        for week in row['weeks']:
            for fixture in week['fixtures']:
                code=fixture['opponent_club_code']
                if code not in {t['code'] for t in teams.values()}:
                    raise ValueError('Unknown opponent crest code')
                crest(code)
        assets[pid]=record
    return {'players':assets,'crests':crests,'generated_assets':False}
