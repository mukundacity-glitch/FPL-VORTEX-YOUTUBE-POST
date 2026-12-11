import json
from pathlib import Path
import tempfile
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from day1_math.ingestion.historical_source import acquire, required_paths, RAW, HEAD
from day1_math.stage4b import validate_rows, validate_measurements, run


class HistoricalSourceTests(unittest.TestCase):
    def test_gw14_scope(self):
        paths = required_paths("2026-27", range(1,15))
        self.assertEqual(len(paths),82)
        self.assertEqual(len(set(paths)),82)
        self.assertIn("data/2025-2026/By Tournament/Premier League/GW38/matches.csv",paths)

    def test_invalid_season(self):
        with self.assertRaises(ValueError):
            required_paths("2026-28", [1])

    def test_duplicate_gameweek(self):
        with self.assertRaises(ValueError):
            required_paths("2026-27",[1,1])

    def test_immutable_download_and_reuse(self):
        rev="a"*40
        urls=[]
        def load(url):
            urls.append(url)
            if url==HEAD:
                return json.dumps({"object":{"sha":rev}}).encode()
            self.assertTrue(url.startswith(RAW+rev+"/"))
            self.assertNotIn(" ",url)
            return b"a,b\n1,2\n"
        with tempfile.TemporaryDirectory() as folder:
            path, manifest=acquire(folder,season="2026-27",settled=[1],load=load)
            self.assertEqual(len(manifest["sha256"]),43)
            self.assertEqual(len(urls),44)
            self.assertEqual(acquire(folder,season="2026-27",settled=[1],
                revision=rev,load=lambda _:self.fail("cache should not download")), (path,manifest))
            (path/"data/2026-2027/players.csv").write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                acquire(folder,season="2026-27",settled=[1],revision=rev,load=load)

    def test_bad_download_not_persisted(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                acquire(folder,season="2026-27",settled=[1],revision="a"*40,
                        load=lambda _: b"Not a CSV")
            self.assertEqual(list(Path(folder).iterdir()),[])

    def test_invalid_revision(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                acquire(folder,season="2026-27",settled=[1],revision="main")

    def test_duplicate_normalized_identity(self):
        with self.assertRaises(ValueError):
            validate_rows([{"id":1},{"id":1}],("id",),"players")

    def test_future_observation(self):
        with self.assertRaises(ValueError):
            validate_measurements([{"match_date":"2026-12-11T00:00:00Z","xg":1}],
                ("xg",),datetime(2026,12,10,tzinfo=timezone.utc))

    def test_nonfinite_observation(self):
        with self.assertRaises(ValueError):
            validate_measurements([{"match_date":"2026-12-09T00:00:00Z","xg":float("nan")}],
                ("xg",),datetime(2026,12,10,tzinfo=timezone.utc))

    def test_freshness_checked_after_normalization(self):
        src={"cutoff":"2026-12-10T12:00:00Z","deadline":"2026-12-12T12:00:00Z",
             "day3_bps":{"season":"2026-27"},"history_gws":[1]}
        with patch("day1_math.stage4b.prepare",return_value={"production_enabled":False}):
            with self.assertRaises(ValueError):
                run(history_cache="/unused",revision="a"*40,capture=lambda:{"official":src},
                    acquire_history=lambda *a,**k:(None,{}),
                    now=lambda:datetime(2026,12,10,13,tzinfo=timezone.utc))
