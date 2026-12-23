import unittest

from day2.youtube import _LOCAL_REASONS, _safe_upload_failure


class UploadFailureReasonTests(unittest.TestCase):
    def test_known_messages_map_to_codes_without_echoing_values(self):
        for text, code in _LOCAL_REASONS:
            message = _safe_upload_failure("verify", RuntimeError(text + " SECRETVALUE"))
            self.assertIn(f"[{code}]", message)
            self.assertNotIn("SECRETVALUE", message)

    def test_unknown_message_reports_type_only(self):
        message = _safe_upload_failure("insert", OSError("SECRETVALUE"))
        self.assertEqual(message, "Day 2 private delivery stopped: insert (OSError)")


if __name__ == "__main__":
    unittest.main()
