"""Exercise the real notebook builders with one strictly validated edition."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from vortex.day1_master_xpts import MODEL
from xg_reports.forecast_inputs import install
from xg_reports.run import load_notebook


def fixture_edition(root):
    now = datetime.now(timezone.utc)
    captured = (now - timedelta(minutes=5)).isoformat()
    players = [dict(id=i, code=100+i, team=i, web_name=f"Player {i}",
                    element_type=3, now_cost=70, status="a") for i in (1, 2)]
    events = [dict(id=1, deadline_time="2026-08-14T18:30:00Z", finished=True)]
    fixtures, team_rows, player_rows, weekly = [], [], [], []
    for gw in range(20, 39):
        deadline = (now + timedelta(days=2 + 7*(gw-20))).isoformat()
        kickoff = (now + timedelta(days=3 + 7*(gw-20))).isoformat()
        events.append(dict(id=gw, deadline_time=deadline, finished=False))
        fixtures.append(dict(id=gw, event=gw, team_h=1, team_a=2, kickoff_time=kickoff))
        team_rows.append(dict(fixture_id=gw, gameweek=gw, home_team_id=1, away_team_id=2,
                              kickoff_time=kickoff, attack_fdr_home=2, attack_fdr_away=4))
        for player in players:
            pid = player["id"]
            player_rows.append(dict(player_id=pid, player_code=player["code"], team_id=pid,
                                    gameweek=gw, fixture_id=gw, calculation_status="READY",
                                    model_version=MODEL, forecast_timestamp=captured,
                                    fixture_expected_points=pid*2., analytical_xpts=pid*2.,
                                    expected_minutes=85., appearance_probability=1.,
                                    start_probability=1., sixty_minute_probability=1.))
            weekly.append(dict(player_id=pid, team_id=pid, gameweek=gw, fixture_count=1,
                               coverage="complete", analytical_xpts=pid*2., expected_minutes=85.))
    meta = dict(season="2026-27", start_gameweek=20, through_gameweek=38,
                calculated_at=captured, target_deadline=events[1]["deadline_time"],
                provider_commit="b"*40, selected_math={"player_forecast":MODEL},
                official_source_sha256={}, scope="fresh_draft_forecast_no_model_promotion")
    tables = dict(player_fixture=player_rows, player_gameweek=weekly,
                  player_horizon=[], team_fixture=team_rows)
    doc = dict(metadata=meta, tables=tables, pending_fixtures=[],
               roster=[dict(player_id=p['id'], player_code=p['code'], team_id=p['team']) for p in players])
    raw = json.dumps(doc).encode()
    receipt = {k:v for k,v in meta.items() if k not in ('official_source_sha256', 'scope')}
    receipt.update(schema_version=1, scope="verified_live_draft_no_consumer_activation",
                   forecast_sha256=sha256(raw).hexdigest(), source_sha256={}, engine_commit="a"*40,
                   run_id="123", run_attempt="1",
                   rows={k:len(v) for k,v in tables.items()})
    root.mkdir()
    (root/'current-predictions.json').write_bytes(raw)
    (root/'receipt.json').write_text(json.dumps(receipt))
    teams = [dict(id=i, short_name=f"T{i}") for i in (1, 2)]
    boot = dict(elements=players, teams=teams, events=events)
    snapshot = SimpleNamespace(players=players, teams={t['id']:t for t in teams},
                               events=events, fixtures=fixtures, gameweek=lambda:20)
    return boot, snapshot, doc, receipt


class SharedForecast(unittest.TestCase):
    def test_next6_and_chip_pool_use_identical_canonical_values_without_old_engine(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/'edition'
            boot, snapshot, doc, receipt = fixture_edition(path)
            notebook = load_notebook()
            install(notebook, path)
            with patch.object(notebook, '_calculate_embedded_forecast', side_effect=AssertionError('Old engine invoked')):
                plan = notebook.build_next6_xpts_players(boot, snapshot)
                players, fixtures, values, calendar = notebook.forecast_pool(snapshot, list(range(20, 39)))
            self.assertEqual(plan['weeks'], list(range(20, 26)))
            self.assertEqual(plan['rows'][0]['player_id'], 2)
            self.assertEqual(plan['rows'][0]['total_xpts'], 24.)
            self.assertEqual(values[0], [2.]*19)
            self.assertEqual(values[1], [4.]*19)
            self.assertEqual(fixtures[0][0]['estimated_xpts'], doc['tables']['player_fixture'][0]['fixture_expected_points'])
            self.assertEqual(plan['forecast_receipt_sha256'], receipt['forecast_sha256'])
            self.assertEqual(snapshot.master_forecast_provenance['receipt_sha256'], receipt['forecast_sha256'])
            self.assertEqual(snapshot.master_forecast_provenance['source_mode'], 'canonical_published_edition')
            self.assertIn('Vortex FPL Data', plan['source'])

    def test_wrong_full_season_totals_fail_before_any_report_input_is_returned(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/'edition'
            boot, snapshot, doc, receipt = fixture_edition(path)
            doc['tables']['player_gameweek'][-1]['analytical_xpts'] = 999.
            raw = json.dumps(doc).encode()
            receipt['forecast_sha256'] = sha256(raw).hexdigest()
            (path/'current-predictions.json').write_bytes(raw)
            (path/'receipt.json').write_text(json.dumps(receipt))
            notebook = load_notebook()
            install(notebook, path)
            with self.assertRaisesRegex(ValueError, 'does not reconcile'):
                notebook.build_next6_xpts_players(boot, snapshot)

    def test_edition_cannot_change_between_reports(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/'edition'
            boot, snapshot, doc, receipt = fixture_edition(path)
            notebook = load_notebook()
            install(notebook, path)
            receipt['engine_commit'] = 'c'*40
            (path/'receipt.json').write_text(json.dumps(receipt))
            with self.assertRaisesRegex(ValueError, 'changed during report generation'):
                notebook.build_next6_xpts_players(boot, snapshot)
