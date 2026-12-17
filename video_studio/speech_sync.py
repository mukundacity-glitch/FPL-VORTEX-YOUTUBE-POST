"""Derive visual focus from actual Ryan word-boundary timestamps.

Only unambiguous name matches are admitted. No timing is invented for
unmatched narration, and the underlying ranked statistics never change.
"""
import math
import re
import unicodedata


def words(text):
    text=unicodedata.normalize('NFKD',str(text)).casefold()
    text=''.join(c for c in text if not unicodedata.combining(c))
    return tuple(re.findall(r'[^\W_]+',text,re.UNICODE))


def row_mentions(rows,cues,roster):
    """Return the first observed mention time for each unique top-five name."""
    players={p['id']:p for p in roster.get('elements',[])}
    teams={t.get('id'):t for t in roster.get('teams',[]) if t.get('id') is not None}
    aliases={}
    for i,row in enumerate(rows):
        names=[row['name']]
        if 'player_id' in row:
            p=players.get(row['player_id'],{})
            names.extend([p.get('web_name',''),
                          ' '.join(filter(None,(p.get('first_name'),p.get('second_name'))))])
        elif 'team_id' in row:
            t=teams.get(row['team_id'],{})
            names.append(t.get('name',''))
        for name in names:
            key=words(name)
            if key and sum(map(len,key))>=3:
                aliases.setdefault(key,set()).add(i)
    stream=[]
    last=-1.
    for cue in cues:
        at=float(cue['start'])
        if not math.isfinite(at) or at<last or at<0:
            raise ValueError('Invalid ordered word boundary')
        last=at
        stream.extend((word,at) for word in words(cue['text']))
    tokens=tuple(w for w,_ in stream)
    matches={}
    for i in range(len(tokens)):
        candidates=[(len(k),next(iter(ids))) for k,ids in aliases.items()
                    if len(ids)==1 and tokens[i:i+len(k)]==k]
        if not candidates:
            continue
        longest=max(n for n,_ in candidates)
        found={rank for n,rank in candidates if n==longest}
        if len(found)==1:
            rank=found.pop()
            if rank<5:
                matches.setdefault(rank,stream[i][1])
    return matches


def ranked_focus_stages(rows,cues,roster,*,start,seconds,fps):
    """All sixteen rows are visible; focus only on a verified spoken mention.

    Clip at frame boundaries, and hold a matched accent until the next
    admitted mention. The first panel frame is already a complete board.
    """
    frames=round(seconds*fps)
    if frames<1 or fps<=0:
        raise ValueError('Invalid ranked panel timing')
    matches=row_mentions(rows,cues,roster)
    changes={0:None}
    for rank,at in sorted(matches.items(),key=lambda kv:kv[1]):
        if start<=at<start+seconds:
            frame=min(frames-1,max(0,math.ceil((at-start)*fps-1e-9)))
            changes[frame]=rank
    edges=sorted([*changes,frames])
    stages=[(changes[a],(b-a)/fps) for a,b in zip(edges,edges[1:]) if b>a]
    return stages,{'top_five_named':len(matches),
                   'top_five_focused':len({r for r,_ in stages if r is not None}),
                   'top_five_expected':min(5,len(rows))}
