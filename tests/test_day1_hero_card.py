import unittest

from vortex.day1_hero_card import forecasts_by_player, hero_mount, readout_cues


class SharedHeroTests(unittest.TestCase):
    def test_only_verified_gameweek_totals_are_exposed_and_zero_is_not_missing(self):
        doc={"tables":{"player_gameweek":[
            {"player_id":5,"gameweek":16,"coverage":"complete","analytical_xpts":0},
            {"player_id":5,"gameweek":17,"coverage":"pending","analytical_xpts":6.2},
            {"player_id":5,"gameweek":18,"coverage":"complete","analytical_xpts":None}]}}
        self.assertEqual(forecasts_by_player(doc),{5:{16:0}})

    def test_difficulty_readout_starts_at_first_measured_word_and_stays_in_beat(self):
        words = [dict(start=start,text=token) for start,token in [
            (.1,"Expected"),(.29,"points"),(.5,"four."),(2.3,"Fixture"),(2.53,"difficulty"),
            (2.78,"is"),(3.15,"two."),(4.2,"Transfers"),(4.42,"out.")]]
        cues = readout_cues(words, start=2, end=4)
        self.assertEqual(cues,[dict(start=2.3,end=3.65,topic="fdr",label="Fixture difficulty",
                                    text="Fixture difficulty is two.")])
        self.assertEqual(len(readout_cues([dict(start=0,text="Fixture"),dict(start=.2,text="arrives")])),0)

    def test_feature_payload_escapes_names_and_never_emits_null_data_as_numbers(self):
        html = hero_mount(dict(name='<img onerror="x">', weekly={16:None}))
        self.assertIn("&lt;img onerror=",html)
        self.assertNotIn("<img onerror=",html)
        self.assertNotIn("NaN",html)
