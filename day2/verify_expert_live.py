"""No-publish CI proof of the current expert collector and canonical ID binding."""
from video_studio.episode_inputs import fetch
import re
from .expert_panel import collect, parse_panel, shortlist, tier

def main():
    # This collector validates opinion identities, not historical forecast math.
    # Bind it to the current official roster, just like the script production route.
    # The canonical forecast/finished-match gates remain in their production consumers.
    bootstrap=fetch('bootstrap-static/')
    upcoming=[e for e in bootstrap['events'] if e.get('is_next')]
    if len(upcoming)!=1 or upcoming[0].get('finished') or type(upcoming[0]['id']) is not int:
        raise ValueError('Official FPL next Gameweek is unresolved')
    gw=upcoming[0]['id']
    panel=collect()
    try:
        evidence=parse_panel(panel,bootstrap,gw)
    except ValueError as exc:
        # A fresh but insufficient panel is a valid negative integration case.
        # Prove the release guard rejects it; do not report a release shortlist.
        if str(exc)!='Under 30 current reported experts; no release':
            raise
        counts=[int(re.fullmatch(r'Calls from (\d+) experts',s['count'])[1]) for s in panel.values()]
        if not counts or len(set(counts))!=1 or tier(counts[0]) is not None:
            raise RuntimeError('Expert threshold guard result inconsistent') from exc
        print(f'PASS Day 2 live expert release guard: GW{gw}; {counts[0]} reported experts; insufficient support rejected; no shortlist/render/upload.')
        return
    players=shortlist(evidence)
    if len(players)!=30 or len({p for p,_ in players})!=30:
        raise RuntimeError("Expert release shortlist not complete")
    print(f"PASS Day 2 live expert collector: GW{gw}; {evidence['reported_experts']} reported experts; 30 distinct canonical identities; no render/upload.")


if __name__ == '__main__':
    main()
