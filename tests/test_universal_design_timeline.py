import copy
import unittest
from design_system.timeline import validate_manifest
from design_system.voice import voice_config, voice_profile, wc_fh_scene_profile

def example():
    config = voice_config()
    name, profile = voice_profile("production_fixed")
    return {
        "contract_version":"1.0.1", "snapshot_id":"test-only",
        "audio_sample_rate_hz":48000, "audio_total_samples":48000,
        "voice_profiles":{"production_fixed":{
            **profile, "provider":config["provider"], "voice_id":name,
            "source_commit":config["source_commit"], "notebook_sha256":config["notebook_sha256"],
            "audio_sha256":"a"*64}},
        "scenes":[{"scene_id":"s1","template_archetype":"hero_spotlight_card",
            "start_sec":0,"end_sec":1,"start_sample":0,"end_sample":48000,
            "narration_text":"Synthetic test only","voice_rate_match_wc_fh":True,
            "snapshot_id":"test-only","voice_profile_id":"production_fixed",
            "bound_metrics":[{"metric_id":"cs","value":0.4,"unit":"probability","minimum":0,"maximum":1}],
            "highlight_targets":[{"target_id":"card","start_sample":0,"end_sample":24000}]}]
    }

class UniversalTimelineTests(unittest.TestCase):
    def test_valid_fixture(self):
        validate_manifest(example())
    def test_reject_mixed_snapshot(self):
        m=example(); m["scenes"][0]["snapshot_id"]="wrong"
        with self.assertRaises(ValueError): validate_manifest(m)
    def test_reject_timing_mismatch(self):
        m=example(); m["scenes"][0]["end_sec"]=0.9
        with self.assertRaises(ValueError): validate_manifest(m)
    def test_reject_overlap(self):
        m=example(); second=copy.deepcopy(m["scenes"][0]); second["scene_id"]="s2"; m["scenes"].append(second)
        with self.assertRaises(ValueError): validate_manifest(m)
    def test_reject_metric(self):
        m=example(); m["scenes"][0]["bound_metrics"][0]["value"]=1.1
        with self.assertRaises(ValueError): validate_manifest(m)
    def test_reject_highlight(self):
        m=example(); m["scenes"][0]["highlight_targets"][0]["end_sample"]=48001
        with self.assertRaises(ValueError): validate_manifest(m)
    def test_reject_voice(self):
        m=example(); m["voice_profiles"]["production_fixed"]["rate"]="+99%"
        with self.assertRaises(ValueError): validate_manifest(m)
    def test_profiles(self):
        self.assertEqual(wc_fh_scene_profile("wc_blueprint"), ("en-GB-RyanNeural", {"rate":"+16%","pitch":"+4Hz","volume":"+0%"}))
        self.assertEqual(wc_fh_scene_profile("other"), ("en-GB-RyanNeural", {"rate":"+7%","pitch":"+0Hz","volume":"+0%"}))

if __name__=="__main__":
    unittest.main()
