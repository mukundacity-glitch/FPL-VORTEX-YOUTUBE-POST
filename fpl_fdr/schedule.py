"""Verified schedule enrichment; PL intervals never masquerade as full recovery."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from urllib.parse import urlparse


def instant(value: str) -> datetime:
    """Parse an explicitly zoned instant and normalise to UTC."""
    result = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('Schedule timestamps require a timezone')
    return result.astimezone(timezone.utc)


def validate(data: dict, teams: list[dict], config: dict) -> None:
    """Require exact official club codes, provenance and bounded coverage assertions."""
    if not isinstance(data, dict) or not isinstance(data.get('events'), list):
        raise ValueError('Invalid schedule envelope')
    instant(data['as_of_utc'])
    codes = {t['short_name'] for t in teams}
    ids = set()
    for event in data['events']:
        if event['id'] in ids or event['type'] not in config['allowed_types'] or not event.get('source'):
            raise ValueError('Invalid schedule identity, type or provenance')
        ids.add(event['id'])
        if not event.get('team_codes') or not set(event['team_codes']).issubset(codes):
            raise ValueError('Schedule club mapping must use exact FPL short_name codes')
        start = instant(event['start_utc'])
        if event.get('end_utc') and instant(event['end_utc']) < start:
            raise ValueError('Invalid schedule interval')
        if event['type'] not in ('BREAK','INTERNATIONAL') and event.get('venue') not in ('H','A','N'):
            raise ValueError('Club match requires explicit venue')
    for coverage in data.get('complete_club_coverage', []):
        if coverage['team_code'] not in codes or not coverage.get('source'):
            raise ValueError('Invalid coverage assertion')
        if instant(coverage['through_utc']) < instant(coverage['from_utc']):
            raise ValueError('Invalid coverage interval')


def collect(client, teams: list[dict], now: datetime, config: dict) -> tuple[dict, str]:
    """Optional maintained JSON feed; no guessed cup ties or presser scraping."""
    address = os.getenv(config['feed_url_env'], '')
    empty = {'events':[], 'complete_club_coverage':[]}
    if not address:
        return empty, 'PL-only: all-competition / international feed not configured'
    parts = urlparse(address)
    if parts.scheme != 'https' or parts.username or parts.password or parts.query:
        return empty, 'Schedule unavailable: use an HTTPS feed without credentials in its URL'
    try:
        feed = client.feed('schedule', address, 'schedule', lambda d: validate(d, teams, config))
        age = (now - instant(feed.data['as_of_utc'])).total_seconds()/3600
        if feed.stale or not 0 <= age <= config['max_feed_age_hours']:
            return empty, 'PL-only: all-competition feed is stale'
        return feed.data, 'Verified supplemental schedule; coverage varies by club and date'
    except (RuntimeError, ValueError, KeyError, TypeError):
        return empty, 'PL-only: invalid or unavailable all-competition feed'


def enrich(rows: list[dict], fixtures: list[dict], teams: list[dict], supplemental: dict, config: dict) -> list[dict]:
    """Kickoff-to-kickoff fractional days; only exact club matches alter club rest.

    National-team matches are annotations: they never reset an entire club's rest.
    Unknown kickoff before a fixture makes its PL interval unknown. Less than 72 h
    is a congestion flag, not an inferred probability that a player will rotate.
    """
    by_code = {t['id']:t['short_name'] for t in teams}
    for row in rows:
        row.update(rest_days=None, rest_basis='unknown', short_rest=False, schedule_events=[])
        if not row.get('kickoff'):
            continue
        kickoff = instant(row['kickoff']);code=by_code[row['team_id']]
        relevant = [e for e in supplemental.get('events',[]) if code in e['team_codes']]
        club_matches = [e for e in relevant if e['type'] not in ('INTERNATIONAL','BREAK') and instant(e['start_utc']) < kickoff]
        prior = [f for f in fixtures if row['team_id'] in (f['team_h'],f['team_a']) and f.get('kickoff_time') and instant(f['kickoff_time']) < kickoff]
        previous = max((instant(f['kickoff_time']) for f in prior),default=None)
        if club_matches:
            previous = max([instant(e['start_utc']) for e in club_matches] + ([previous] if previous else []))
        # An undated outstanding fixture may precede this match; do not fabricate rest.
        uncertain = any(not f.get('kickoff_time') and not f.get('finished') and row['team_id'] in (f['team_h'],f['team_a']) and f['id'] != row['fixture_id'] for f in fixtures)
        if previous and not uncertain:
            row['rest_days'] = (kickoff-previous).total_seconds()/86400
            complete = any(c['team_code']==code and instant(c['from_utc']) <= previous and instant(c['through_utc']) >= kickoff for c in supplemental.get('complete_club_coverage',[]))
            row['rest_basis'] = 'all club competitions' if complete else 'PL + known club games; incomplete' if club_matches else 'PL-only; other games unknown'
            row['short_rest'] = row['rest_days'] < config['short_rest_days']
        lower = previous or kickoff
        row['schedule_events'] = [e for e in relevant if instant(e['start_utc']) <= kickoff and instant(e.get('end_utc') or e['start_utc']) >= lower]
    return rows
