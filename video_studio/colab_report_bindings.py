"""Bind the original Colab report definitions to one verified completed-fixture edition.

Observed results and transfer counters are not model predictions. The canonical
forecast remains unchanged and its training cutoff is not extended here.
"""
from video_studio.report_observations import observed_report_tables


def build_colab_observations(bootstrap, fixtures, *, target_gameweek, cache_dir, fetch,
                             build=observed_report_tables):
    edition=build(bootstrap,fixtures,cache_dir=cache_dir,fetch=lambda path:fetch(path.lstrip('/')))
    period=edition['period']
    if period['target_gameweek']!=target_gameweek or period['gameweek']!=target_gameweek-1:
        raise ValueError('Colab observation cutoff does not reach the previous Gameweek')
    reports={}
    for source,report in edition['reports'].items():
        rows=[]
        for original in report['rows']:
            row=dict(original)
            if source=='TEAM_STATS':
                row.update(name=row['team'],matches_played=row['mp'],
                    fpl_points_per_match=row['pts_per_game'],goals_per_match=row['goals_per_game'],
                    xg_per_match=row['xg_per_game'],clean_sheet_pct=row['cs_pct'],
                    clean_sheets=row['cs'],defcon_hits_per_match=row['dc_hits_per_game'])
            elif source=='DEFCON':
                row['defcon_hit_pct']=row['defcon_hit_rate_pct']
            rows.append(row)
        report=dict(report,rows=rows,observed_period=dict(period))
        if source=='OWNERSHIP':
            report.update(calculated_at=period['retrieved_utc'],gameweek=target_gameweek,
                transfer_counters_available=True,
                transfer_in_rows=sorted(rows,key=lambda r:(-r['transfers_in'],r['player_id']))[:8],
                transfer_out_rows=sorted(rows,key=lambda r:(-r['transfers_out'],r['player_id']))[:8])
        reports[source]=report
    observations={}
    for original in edition['season_player_observations']:
        row=dict(original)
        hit_rate=row.get('defcon_threshold_frequency')
        row['defcon_hit_pct']=None if hit_rate is None else hit_rate*100
        observations[row['player_id']]=row
    return reports,observations
