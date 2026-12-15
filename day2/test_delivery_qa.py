import unittest
from copy import deepcopy

from day2.delivery_qa import verify_streams
from day2.shared import SPECS


def fixture(mode="final"):
    width, height, rate = SPECS[mode]
    return [
        {"codec_type": "video", "codec_name": "h264", "width": width,
         "height": height, "r_frame_rate": str(rate), "avg_frame_rate": str(rate)},
        {"codec_type": "audio", "codec_name": "aac"},
    ]


class DeliveryRateTests(unittest.TestCase):
    def test_exact_failed_production_average(self):
        streams = fixture()
        streams[0]["avg_frame_rate"] = "831150000/27709739"
        self.assertNotEqual(streams[0]["avg_frame_rate"], "30")
        result = verify_streams(streams, SPECS["final"])
        self.assertEqual(result["nominal_fps"], 30)
        self.assertAlmostEqual(result["average_fps"], 29.995, places=3)

    def test_both_delivery_profiles(self):
        for mode in SPECS:
            with self.subTest(mode=mode):
                self.assertEqual(verify_streams(fixture(mode), SPECS[mode])["nominal_fps"], SPECS[mode][2])

    def test_bad_rates_and_wrong_nominal_rejected(self):
        for field, value in (
            ("avg_frame_rate", "0/0"), ("avg_frame_rate", "0"),
            ("avg_frame_rate", "24"), ("avg_frame_rate", "30000/1001"),
            ("r_frame_rate", "30000/1001"), ("r_frame_rate", "60"),
            ("r_frame_rate", "N/A"), ("avg_frame_rate", None),
        ):
            streams = fixture()
            streams[0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(RuntimeError):
                verify_streams(streams, SPECS["final"])

    def test_resolution_codec_and_audio_remain_strict(self):
        for field, value in (("width", 1920), ("height", 1080), ("codec_name", "hevc")):
            streams = fixture()
            streams[0][field] = value
            with self.subTest(field=field), self.assertRaises(RuntimeError):
                verify_streams(streams, SPECS["final"])
        for streams in (fixture()[:1], fixture() + [fixture()[1]],
                        [fixture()[0], {"codec_type": "audio", "codec_name": "mp3"}]):
            with self.assertRaises(RuntimeError):
                verify_streams(streams, SPECS["final"])


if __name__ == "__main__":
    unittest.main()
