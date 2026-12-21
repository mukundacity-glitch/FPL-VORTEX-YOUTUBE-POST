"""Scene 2 player introduction and landing contract for the REAL Day 1 renderer."""
import ast
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SOURCE=(ROOT/"1_final_day1.py").read_text(encoding="utf-8")

def script_literal(name):
    tree=ast.parse(SOURCE)
    for node in tree.body:
        if isinstance(node,ast.Assign):
            if any(isinstance(x,ast.Name) and x.id==name for x in node.targets):
                try:
                    value=ast.literal_eval(node.value)
                except (ValueError, TypeError):
                    continue
                if isinstance(value,str) and 'vx-review-engine' in value:
                    return value
    raise AssertionError("Existing Day 1 review engine missing")

class Scene2RendererIntegrationTests(unittest.TestCase):
    def test_review_uses_the_pitch_and_the_new_spotlight_only(self):
        js = script_literal("JS")
        spotlight = (ROOT / "vortex" / "day1_spotlight.js").read_text()
        self.assertIn("VX.starters.map(p=>pitchCard(p))", js)
        self.assertNotIn("window.VXPlayerCard.mount(hw, desk.card)", js)
        self.assertIn("window.VXHero.mountHero", spotlight)
        self.assertNotIn("vxHeroFlight", js)
        self.assertNotIn("mount(hw, p.card", js)
        self.assertIn("window.__seek", spotlight)
        self.assertIn("board.replaceChildren(renderCard(p,desk?.action),right)", spotlight)

    def test_review_preserves_original_table_captain_and_market_desk(self):
        js=script_literal("JS")
        for token in ('#captainReturn','#gwPoints','#overallRank',
                      '#benchPoints','#hitPoints','VX.market_cards',
                      '.reviewPanel .metric','pitchGW'):
            self.assertIn(token,SOURCE,token)

    def test_scene2_review_table_is_hidden_at_frame_zero(self):
        js=script_literal("JS")
        self.assertIn('t >= Number(timing.review_title_at ?? 0) + 0.60',js)
        self.assertIn('t < Number(firstPlayer?.reveal_at || 0)',js)
        self.assertIn('const scoreboardOpening = el.classList.contains("reviewPanel") &&',js)

    def test_capture_validates_the_named_spotlight_and_return_to_pitch(self):
        self.assertIn('before["pitchFocusId"] != first_id', SOURCE)
        self.assertIn('goalkeeper_state["spotlightPlayerId"] != first_id', SOURCE)
        self.assertIn('exiting_state["spotlightBars"] != exiting_state["spotlightExpected"]', SOURCE)
        self.assertIn('gone_state["spotlight"] or gone_state["pitchPlayers"] != 11', SOURCE)
        self.assertIn('begin - .48, min(stop, begin + 2.6)', SOURCE)

    def test_extracted_review_js_parses_in_node(self):
        js=script_literal("JS").replace("__VX_DATA__","{}")
        js=re.sub(r'^\s*<script[^>]*>\s*','',js).replace("</script>","")
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"scene2-review.js"
            path.write_text(js,encoding="utf-8")
            result=subprocess.run(["node","--check",str(path)],
                                  capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)


class HistoryLookup(unittest.TestCase):
    def test_review_uses_loaded_fpl_module(self):
        from unittest.mock import MagicMock
        module = MagicMock()
        module._vx_get_json.return_value = {"history": [{"fixture": 4}]}
        scope = dict(_fpl_module=module, boot={"events": []}, pkg={"gw": 8},
                     review_teams={}, all_review_fixtures=[], recent_settled_matches=MagicMock())
        lookup = SOURCE.split("def _vx_review_recent_matches", 1)[1].split("with ThreadPoolExecutor", 1)[0]
        exec("def _vx_review_recent_matches" + lookup, scope)
        scope["_vx_review_recent_matches"]({"id": 37})
        module._vx_get_json.assert_called_once_with(
            module._vx_http_session.return_value.__enter__.return_value, "/element-summary/37/")
        scope["recent_settled_matches"].assert_called_once_with([{"fixture": 4}], [], [], {}, 8)


if __name__ == "__main__":
    unittest.main()
