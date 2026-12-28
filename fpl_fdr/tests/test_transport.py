"""Regression tests for the standalone FPL-FDR source transport."""
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import Mock, patch
import unittest

import requests
from fpl_fdr.feeds import Client, bootstrap, FPL_REQUEST_HEADERS


class TransportTests(unittest.TestCase):
    def client(self, directory):
        return Client(Path(directory),dict(attempts=3,request_interval_seconds=0,
            timeout_seconds=10,backoff_seconds=1,ttl_seconds={"bootstrap":0},
            max_stale_seconds=3600),datetime.now(timezone.utc))

    def test_official_browser_headers_only_for_fpl(self):
        with TemporaryDirectory() as tmp:
            c=self.client(tmp)
            response=Mock(status_code=200)
            response.json.return_value={"ok":True}
            with patch.object(c.session,"get",return_value=response) as get:
                self.assertEqual(c.request("https://fantasy.premierleague.com/api/bootstrap-static/"),{"ok":True})
                self.assertEqual(get.call_args.kwargs["headers"],FPL_REQUEST_HEADERS)
                c.request("https://example.org/odds",params={"apiKey":"secret"})
                self.assertEqual(get.call_args.kwargs["headers"],{})

    def test_odds_error_only_discloses_known_codes(self):
        with TemporaryDirectory() as tmp:
            c = self.client(tmp)
            response = Mock(status_code=401)
            response.raise_for_status.side_effect = requests.HTTPError("secret")
            for code in ("OUT_OF_USAGE_CREDITS", "INVALID_KEY", "secret"):
                response.json.return_value = {"error_code": code, "message": "secret"}
                with patch.object(c.session, "get", return_value=response):
                    with self.assertRaisesRegex(RuntimeError, "HTTP 401") as failure:
                        c.request("https://api.the-odds-api.com/v4/odds", params={"apiKey":"secret"})
                    self.assertNotIn("secret", str(failure.exception))
                    if code != "secret":
                        self.assertIn(code, str(failure.exception))

    def test_403_exposes_status_but_not_query_secret(self):
        with TemporaryDirectory() as tmp:
            c=self.client(tmp)
            response=Mock(status_code=403)
            response.raise_for_status.side_effect=requests.HTTPError("private secret")
            with patch.object(c.session,"get",return_value=response) as get:
                with self.assertRaisesRegex(RuntimeError,"HTTP 403") as failure:
                    c.feed("bootstrap","https://fantasy.premierleague.com/api/bootstrap-static/?key=private-secret",
                           "bootstrap",bootstrap,force_refresh=True)
                self.assertNotIn("private-secret",str(failure.exception))
                self.assertEqual(get.call_count,1)

    def test_bounded_retry_and_no_stale_response_status(self):
        with TemporaryDirectory() as tmp:
            c=self.client(tmp)
            bad=Mock(status_code=503,headers={"Retry-After":"2"})
            bad.raise_for_status.side_effect=requests.HTTPError("unavailable")
            good=Mock(status_code=200)
            good.json.return_value={"ok":True}
            with patch.object(c.session,"get",side_effect=[bad,requests.ConnectionError("reset"),good]) as get, patch("fpl_fdr.feeds.time.sleep"):
                self.assertEqual(c.request("https://fantasy.premierleague.com/api/fixtures/"),{"ok":True})
                self.assertEqual(get.call_count,3)

    def test_no_cache_no_fabricated_data(self):
        with TemporaryDirectory() as tmp:
            c=self.client(tmp)
            response=Mock(status_code=200)
            response.json.return_value={}
            with patch.object(c.session,"get",return_value=response):
                with self.assertRaisesRegex(RuntimeError,"No usable last-good payload for bootstrap: ValueError"):
                    c.feed("bootstrap","https://fantasy.premierleague.com/api/bootstrap-static/",
                           "bootstrap",bootstrap,force_refresh=True)
