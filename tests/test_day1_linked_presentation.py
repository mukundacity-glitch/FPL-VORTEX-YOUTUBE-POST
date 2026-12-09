import asyncio
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

from vortex.day1_master_presentation import speech_arguments
from vortex.day1_shared_inputs import bootstrap_market, materialize_source
from vortex import day1_transfer_outlook as market
from vortex import day1_value_render as board


VOICE = {"voice": "en-GB-RyanNeural", "profiles": {"default": {"rate": "+7%", "pitch": "+0Hz", "volume": "+0%"}}}


class LinkedTest(unittest.TestCase):
    def setUp(self):
        self.original = {"events": [{"id": 15, "is_next": True}], "teams": [],
                         "element_types": [{"id": 1, "singular_name": "Goalkeeper", "singular_name_short": "GKP"}],
                         "elements": [{"id": 1, "code": 500, "team": 4, "element_type": 1,
                                       "web_name": "Player", "now_cost": 52, "transfers_in_event": 1,
                                       "transfers_out_event": 9, "form": "2.0"}]}
        self.packet = {"planning_gameweek": 15, "market_as_of": "2026-12-09T13:00:00Z",
                       "players": [{"player_id": 1, "player_code": 500, "team_id": 4,
                                    "transfers_in_event": 99, "transfers_out_event": 4,
                                    "price_gbp_m": 4.3, "ownership_pct": 1.2, "availability_status": "a",
                                    "chance_of_playing_next_round_pct": None}]}

    def test_shared_counts_and_price_win_without_mutating_live_fixture_context(self):
        a = market.build_outlook(self.original, [], 15, datetime.now(timezone.utc), shared_packet=self.packet)
        self.assertEqual((a["in"][0]["net"], a["in"][0]["price"]), (95, 4.3))
        self.assertEqual(a["captured"], "2026-12-09T13:00:00+00:00")
        self.assertEqual(self.original["elements"][0]["now_cost"], 52)

    def test_wrong_gameweek_and_identity_refused(self):
        with self.assertRaisesRegex(ValueError, "gameweek"):
            bootstrap_market(self.packet, self.original, gameweek=16)
        self.packet["players"][0]["team_id"] = 5
        with self.assertRaisesRegex(ValueError, "club changed"):
            bootstrap_market(self.packet, self.original, gameweek=15)

    def test_presentation_hook_does_not_replace_header_footer_or_cues(self):
        b = market.build_outlook(self.original, [], 15, datetime.now(timezone.utc), shared_packet=self.packet)
        args = (b, [], {1: (None, None)}, [], '<svg id="existing-logo"></svg>')
        legacy = market.render(*args)
        css = "main .panel{color:#FFFFFF}"
        with patch("vortex.day1_master_presentation.market_css", return_value=css):
            shared = market.render(*args, shared_graphics={"test": True}, profile=Path("."))
        self.assertIn(css, shared)
        self.assertEqual(legacy.split("</style>", 1)[1], shared.split("</style>", 1)[1])

    def test_shared_voice_sent_to_existing_tts(self):
        self.assertEqual(speech_arguments(VOICE)["rate"], "+7%")
        with TemporaryDirectory() as tmp, patch.object(board.edge_tts, "Communicate") as speak, \
                patch.object(board, "run"), patch.object(board, "duration", return_value=1):
            speak.return_value.save = AsyncMock()
            asyncio.run(board.render_voice([(1, "Existing script")], Path(tmp), shared_voice=VOICE))
        speak.assert_called_once_with("Existing script", voice="en-GB-RyanNeural", rate="+7%", pitch="+0Hz", volume="+0%")

    def test_unpinned_source_bytes_rejected(self):
        import base64
        def get(path):
            return {"path": path.split("?")[0].removeprefix("/contents/"), "type": "file",
                    "size": 2, "encoding": "base64", "content": base64.b64encode(b"{}").decode()}
        with TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "digest"):
            materialize_source(Path(tmp), None, request=get)
