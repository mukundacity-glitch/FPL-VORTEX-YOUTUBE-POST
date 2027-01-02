"""Real deadline gates and bounded source refresh, without network or sleeps."""
import hashlib
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from xg_reports.analysis import EditionPending, load_edition
from xg_reports.current_edition import refresh_consumer, wait_for_current


def edition(directory, gw, deadline, calculated):
    metadata = dict(season="2026-27", start_gameweek=gw, target_deadline=deadline,
                    calculated_at=calculated.isoformat(), selected_math={})
    doc = dict(metadata=dict(metadata, scope="fresh_draft_forecast_no_model_promotion"),
               roster=[dict(player_id=1, player_code=101, team_id=1)],
               tables={"team_fixture": [dict(fixture_id=gw, gameweek=gw,
                                             home_team_id=1, away_team_id=2)]})
    raw = json.dumps(doc).encode()
    receipt = dict(metadata, scope="verified_live_draft_no_consumer_activation",
                   forecast_sha256=hashlib.sha256(raw).hexdigest())
    directory.mkdir(exist_ok=True)
    (directory / "current-predictions.json").write_bytes(raw)
    (directory / "receipt.json").write_text(json.dumps(receipt))


class DeadlineSelection(unittest.TestCase):
    def test_rolls_at_deadline_even_with_no_finished_match_and_lagging_flags(self):
        clock = datetime(2027, 1, 1, 18, 30, tzinfo=timezone.utc)
        for current in (6, 19, 37):
            following = current + 1
            old_deadline = clock.isoformat()
            new_deadline = (clock + timedelta(days=4)).isoformat()
            boot = {"events": [dict(id=1, deadline_time="2026-08-14T18:30:00Z", finished=True),
                               dict(id=current, deadline_time=old_deadline, finished=False, is_current=True),
                               dict(id=following, deadline_time=new_deadline, finished=False, is_next=False)],
                    "elements": [dict(id=1, code=101, team=1)]}
            for finished_match in (False, True):
                fixtures = [dict(id=current, event=current, team_h=1, team_a=2,
                                 finished=finished_match),
                            dict(id=following, event=following, team_h=1, team_a=2, finished=False)]
                for offset in (-1, 0, 1):
                    with self.subTest(current=current, finished_match=finished_match, offset=offset), TemporaryDirectory() as temp:
                        now = clock + timedelta(seconds=offset)
                        expected = current if offset < 0 else following
                        target = old_deadline if offset < 0 else new_deadline
                        path = Path(temp) / "edition"
                        edition(path, expected, target, now - timedelta(minutes=5))
                        _, receipt = load_edition(path, boot, fixtures, now)
                        self.assertEqual(receipt["start_gameweek"], expected)
                        if offset >= 0:
                            edition(path, current, old_deadline, now - timedelta(minutes=5))
                            with self.assertRaisesRegex(EditionPending, f"required GW{following}"):
                                load_edition(path, boot, fixtures, now)

    def test_bad_digest_is_terminal_even_for_old_gameweek(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            now = datetime(2027, 1, 2, tzinfo=timezone.utc)
            edition(path, 19, "2027-01-01T18:30:00Z", now - timedelta(hours=1))
            (path / "current-predictions.json").write_bytes(b'{"metadata":{}}')
            with self.assertRaisesRegex(ValueError, "digest mismatch") as caught:
                load_edition(path, {}, [], now)
            self.assertNotIsInstance(caught.exception, EditionPending)


class PublicationWait(unittest.TestCase):
    def test_late_publication_reloads_official_context_and_promotes_only_new_edition(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            consumer = root / "consumer"
            output = root / "out"
            now = datetime.now(timezone.utc)
            deadlines = [(now - timedelta(hours=1)).isoformat(), (now + timedelta(days=4)).isoformat()]
            boot = {"events": [dict(id=1, deadline_time="2026-08-14T18:30:00Z", finished=True),
                               dict(id=19, deadline_time=deadlines[0], finished=False),
                               dict(id=20, deadline_time=deadlines[1], finished=False)],
                    "elements": [dict(id=1, code=101, team=1)]}
            fixtures = [dict(id=20, event=20, team_h=1, team_a=2)]
            published = [19]

            def download(source, stage, token):
                gw = published[0]
                edition(stage, gw, deadlines[gw - 19], now - timedelta(hours=2))
                return json.loads((stage / "receipt.json").read_text())

            def refresh(source, token):
                self.assertFalse(output.exists())
                self.assertEqual(list(root.glob(".xg-verified-*")), [])
                published[0] = 20

            with patch('xg_reports.current_edition.official_context', return_value=(boot, fixtures)) as official, \
                 patch('xg_reports.current_edition.fetch_full', side_effect=download), \
                 patch('xg_reports.current_edition.refresh_consumer', side_effect=refresh), \
                 patch('xg_reports.current_edition.time.sleep') as sleep:
                result = wait_for_current(consumer, output, 'read-token', wait_seconds=10, poll_seconds=1)
            self.assertEqual(result['start_gameweek'], 20)
            self.assertEqual(official.call_count, 2)
            sleep.assert_called_once()
            self.assertEqual(json.loads((output / 'receipt.json').read_text())['start_gameweek'], 20)

    def test_timeout_never_returns_retained_data(self):
        with patch('xg_reports.current_edition.fetch', side_effect=EditionPending('required GW20')), \
             patch('xg_reports.current_edition.time.monotonic', side_effect=[0, 31]), \
             patch('xg_reports.current_edition.time.sleep') as sleep, \
             patch('xg_reports.current_edition.refresh_consumer') as refresh:
            with self.assertRaisesRegex(TimeoutError, 'required GW20'):
                wait_for_current('consumer', 'out', 'token', wait_seconds=30)
        sleep.assert_not_called()
        refresh.assert_not_called()

    def test_invalid_forecast_is_not_retried(self):
        with patch('xg_reports.current_edition.fetch', side_effect=ValueError('digest mismatch')), \
             patch('xg_reports.current_edition.time.sleep') as sleep:
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                wait_for_current('consumer', 'out', 'token')
        sleep.assert_not_called()

    def test_no_wait_option(self):
        with patch('xg_reports.current_edition.fetch', side_effect=EditionPending('late')), \
             patch('xg_reports.current_edition.time.sleep') as sleep:
            with self.assertRaises(EditionPending):
                wait_for_current('consumer', 'out', 'token', wait_seconds=0)
        sleep.assert_not_called()

    def test_refresh_rejects_untrusted_or_modified_checkout_without_fetching(self):
        root = Path('/tmp/fpl-data-checkout')
        for origin, status in (('https://example.com/untrusted', ''),
                               ('https://github.com/mukundacity-glitch/MY-FPL-DATA', ' M consumer/current.py')):
            with self.subTest(origin=origin, status=status), \
                 patch('xg_reports.current_edition.subprocess.check_output', side_effect=[str(root), origin, status]) as git:
                with self.assertRaises(ValueError):
                    refresh_consumer(root / 'consumer', 'private-token')
                self.assertFalse(any('fetch' in call.args[0] for call in git.call_args_list))
