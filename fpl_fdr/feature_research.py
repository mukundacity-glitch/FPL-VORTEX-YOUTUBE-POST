"""Evidence-gated feature and player-point research; no production callers."""
from __future__ import annotations

import math
from collections import Counter
from datetime import timedelta

import numpy as np

from .temporal import instant, asof_rows, validate_timing


def _number(x, minimum=0, maximum=math.inf):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or not minimum<=x<=maximum:
        raise ValueError('Invalid finite numeric input')
    return float(x)


def market_budget(remaining, cost, reserve=0):
    """Decide whether one request fits a known provider credit balance.

    Unknown provider balance must be surfaced, not presumed infinite. The
    caller must reserve actual billed credits transactionally before fetching.
    """
    if remaining is None:
        return {'allowed':False,'reason':'provider credit balance unavailable'}
    if any(isinstance(x,bool) or not isinstance(x,int) or x<0 for x in (remaining,cost,reserve)) or cost==0:
        raise ValueError('Invalid market credit accounting')
    return {'allowed':remaining-cost>=reserve,'remaining_after':remaining-cost if remaining-cost>=reserve else remaining,
            'reason':'within reserve' if remaining-cost>=reserve else 'quota reserve reached'}


def market_observation(record, cutoff, deadline, kickoff, max_age_seconds=900):
    """Validate a provider-observed probability vector at the original forecast cutoff."""
    cutoff=instant(cutoff)
    if not record or cutoff>=min(instant(deadline),instant(kickoff)):
        return None
    if validate_timing(record)>cutoff or not record.get('source_as_of_utc'):
        return None
    source=instant(record['source_as_of_utc'])
    age=(cutoff-source).total_seconds()
    if not 0<=age<=max_age_seconds:
        return None
    probs=record.get('probabilities')
    if not isinstance(probs,list) or len(probs)!=4:
        raise ValueError('Expected complete home/draw/away/total probabilities')
    p=[_number(x,0,1) for x in probs]
    if not math.isclose(sum(p[:3]),1,abs_tol=1e-8,rel_tol=0):
        raise ValueError('Invalid 1X2 mass')
    return p


def congestion(records, coverage, club, target, cutoff):
    """Rest, match counts and prior travel only with verified bounded club coverage.

    Known schedules may contain future club matches; no player international duty
    can reset club rest. No numeric fatigue effect is fitted or invented.
    """
    target,cutoff=instant(target),instant(cutoff)
    if cutoff>=target:
        raise ValueError('Forecast cutoff must precede target kickoff')
    start=target-timedelta(days=28)
    known=asof_rows(coverage,cutoff,('coverage_id',),('club','from_utc','through_utc','source'))
    if not any(r['club']==club and r['source'] and instant(r['from_utc'])<=start and instant(r['through_utc'])>=target for r in known):
        return {'available':False,'reason':'complete 28-day club competition coverage unavailable'}
    fields=('club','kickoff','competition','venue','distance_km','source')
    rows=asof_rows(records,cutoff,('match_id','club'),tuple(k for k in fields if k!='club'))
    prior=[]
    for r in rows:
        if r['club']!=club or r['competition'] in ('INTERNATIONAL','BREAK'):
            continue
        when=instant(r['kickoff'])
        if start<=when<target:
            if r['venue'] not in ('H','A','N') or not r['source']:
                raise ValueError('Missing match provenance or venue')
            if r['distance_km'] is not None:
                _number(r['distance_km'])
            prior.append((when,r))
    prior.sort(key=lambda x:x[0])
    if len({x[0] for x in prior})!=len(prior):
        raise ValueError('Duplicate club kickoff')
    travel=[r['distance_km'] for _,r in prior]
    return {'available':True,'rest_days':(target-prior[-1][0]).total_seconds()/86400 if prior else None,
            'matches_7d':sum(t>=target-timedelta(days=7) for t,_ in prior),
            'matches_14d':sum(t>=target-timedelta(days=14) for t,_ in prior),
            'matches_28d':len(prior),
            'known_travel_km_28d':sum(travel) if all(x is not None for x in travel) else None,
            'fatigue_coefficient':None,'interpretation':'scheduled kickoff gaps; not physical recovery'}


def minutes_distribution(rows, player, cutoff, *, min_matches=6, half_life_days=45, availability=None):
    """Time-decayed empirical start/minutes distribution including verified zero-minute fixtures.

    Requires historical team membership and full appearance coverage upstream.
    Availability is optional, explicitly supplied probability, not inferred from news.
    """
    if isinstance(min_matches,bool) or not isinstance(min_matches,int) or min_matches<1:
        raise ValueError('Invalid minimum appearance count')
    half_life_days=_number(half_life_days,1)
    cutoff=instant(cutoff)
    known=asof_rows(rows,cutoff,('fixture_id','player_uid'),('kickoff','minutes','started','membership_verified','coverage_verified'))
    samples=[]
    for r in known:
        if r['player_uid']!=player:
            continue
        if instant(r['kickoff'])>=cutoff or not r['membership_verified'] or not r['coverage_verified']:
            continue
        m=r['minutes']
        if isinstance(m,bool) or not isinstance(m,int) or not 0<=m<=130 or not isinstance(r['started'],bool) or (r['started'] and m==0):
            raise ValueError('Invalid historical minutes/start observation')
        age=(cutoff-instant(r['kickoff'])).total_seconds()/86400
        samples.append((m,r['started'],.5**(age/half_life_days)))
    if len(samples)<min_matches:
        return {'available':False,'reason':'insufficient verified historical appearances','matches':len(samples)}
    mass=Counter()
    total=sum(w for _,_,w in samples)
    for m,s,w in samples:
        mass[(m,s)]+=w/total
    if availability is not None:
        q=_number(availability,0,1)
        mass=Counter({k:p*q for k,p in mass.items()})
        mass[(0,False)]+=1-q
    dist=[{'minutes':m,'started':s,'probability':float(p)} for (m,s),p in sorted(mass.items())]
    return {'available':True,'matches':len(samples),'expected_minutes':sum(r['minutes']*r['probability'] for r in dist),
            'start_probability':sum(r['probability'] for r in dist if r['started']),
            'p60':sum(r['probability'] for r in dist if r['minutes']>=60),'distribution':dist,
            'calibrated':False}


POSITIONS=('GK','DEF','MID','FWD')
EVENT_COUNTS=('goals','assists','clean_sheet','saves','penalty_saves','penalty_misses','goals_conceded',
              'yellow_cards','red_cards','own_goals','bonus','defensive_contributions')


def expected_points(scenarios, position, rules, season):
    """Expectation over supplied joint player outcomes using explicit season rules.

    No missing event is assumed zero and no independence between minutes, returns
    and clean sheets is implied. Rules must be supplied with season/source.
    """
    if position not in POSITIONS or rules.get('season')!=season or not rules.get('source'):
        raise ValueError('Versioned scoring rules required for requested position/season')
    if not scenarios:
        return {'available':False,'reason':'verified joint player outcome distribution unavailable'}
    table=rules['positions'][position]
    # The rule specification explicitly provides points and thresholds, including
    # zero-valued rules for positions to which an event does not apply.
    required=('appearance_short','appearance_long','appearance_threshold','goal','assist','clean_sheet',
              'save_points','saves_per_award','penalty_save','penalty_miss','conceded_points','conceded_per_award',
              'yellow_card','red_card','own_goal','bonus_multiplier','defensive_points','defensive_threshold')
    if any(k not in table for k in required):
        raise ValueError('Incomplete season scoring table')
    for k in required:
        _number(table[k],1 if k in ('appearance_threshold','saves_per_award','conceded_per_award','defensive_threshold') else -math.inf)
    total=0.; value=0.; values=[]
    for row in scenarios:
        p=_number(row['probability'],0,1)
        m=row['minutes']
        if isinstance(m,bool) or not isinstance(m,int) or not 0<=m<=130:
            raise ValueError('Invalid scenario minutes')
        e={k:row[k] for k in EVENT_COUNTS}
        if any(isinstance(v,bool) or not isinstance(v,int) or v<0 for v in e.values()) or e['clean_sheet'] not in (0,1) or e['bonus']>3:
            raise ValueError('Invalid player outcome counts')
        if m==0 and any(e.values()):
            raise ValueError('Nonappearance cannot produce playing returns')
        if e['clean_sheet'] and e['goals_conceded']:
            raise ValueError('Contradictory clean sheet and conceded events')
        appeared=m>0
        long=m>=table['appearance_threshold']
        points=(table['appearance_long'] if long else table['appearance_short'] if appeared else 0)
        points+=e['goals']*table['goal']+e['assists']*table['assist']
        points+=e['clean_sheet']*table['clean_sheet'] if long else 0
        points+=int(e['saves']//table['saves_per_award'])*table['save_points']
        points+=e['penalty_saves']*table['penalty_save']+e['penalty_misses']*table['penalty_miss']
        points+=int(e['goals_conceded']//table['conceded_per_award'])*table['conceded_points']
        points+=e['yellow_cards']*table['yellow_card']+e['red_cards']*table['red_card']+e['own_goals']*table['own_goal']
        points+=e['bonus']*table['bonus_multiplier']
        points+=table['defensive_points'] if e['defensive_contributions']>=table['defensive_threshold'] else 0
        total+=p;value+=p*points;values.append({'points':float(points),'probability':p})
    if not math.isclose(total,1,abs_tol=1e-9,rel_tol=0):
        raise ValueError('Player outcome probability mass must sum to one')
    return {'available':True,'expected_points':value,'season':season,'rules_source':rules['source'],
            'outcomes':values,'calibrated':False}


def position_fdr(expected_points_value, hard_reference, easy_reference):
    """Continuous 1–5 planning scale using fixed, position-specific point references."""
    low=_number(hard_reference,-math.inf); high=_number(easy_reference,-math.inf)
    if high<=low:raise ValueError('Invalid position-specific anchors')
    x=_number(expected_points_value,-math.inf)
    return float(np.clip(5-4*(x-low)/(high-low),1,5))


def tactical_rates(rows, team, cutoff, *, min_matches=5, half_life_days=120):
    """Strictly observed, coverage-verified event rates, not inferred tactical effects."""
    fields=('kickoff','team','minutes','set_piece_xg','open_play_xg','penalty_xg','post_shot_xg_against','goals_against','coverage_verified')
    known=asof_rows(rows,cutoff,('fixture_id','team'),tuple(k for k in fields if k!='team'))
    cutoff=instant(cutoff)
    half_life_days=_number(half_life_days,1)
    if isinstance(min_matches,bool) or not isinstance(min_matches,int) or min_matches<1:
        raise ValueError('Invalid sample requirement')
    counts=Counter();denom=0.;n=0
    for r in known:
        if r['team']!=team or not r['coverage_verified'] or instant(r['kickoff'])>=cutoff:
            continue
        duration=_number(r['minutes'],1,130)
        w=.5**(((cutoff-instant(r['kickoff'])).total_seconds()/86400)/half_life_days)
        for key in ('set_piece_xg','open_play_xg','penalty_xg','post_shot_xg_against','goals_against'):
            counts[key]+=w*_number(r[key])
        denom+=w*duration/90;n+=1
    if n<min_matches:
        return {'available':False,'matches':n,'reason':'insufficient permissioned event-level coverage'}
    return {'available':True,'matches':n,'per90':{k:v/denom for k,v in counts.items()},'predictive_effect_validated':False}
