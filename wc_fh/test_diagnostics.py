import unittest

from wc_fh.diagnostics import checkpoint


class CheckpointTests(unittest.TestCase):
    def test_cell_start(self):
        self.assertEqual(checkpoint("14"), "Cell 14")
        self.assertEqual(checkpoint("0C"), "Cell 0C")
        self.assertEqual(checkpoint("14\n::error::secret"), "Setup or verification")

    def test_safe_location(self):
        def verify_layout():
            raise ValueError("private token /private/path\n::error::unsafe")

        try:
            verify_layout()
        except ValueError as error:
            result = checkpoint("14", error)
        self.assertRegex(result, r"^Cell 14 ValueError at .*verify_layout:[0-9]+$")
        self.assertNotIn("private", result)
        self.assertNotIn("unsafe", result)
        self.assertLess(len(result), 256)

    def test_unknown_exception_and_missing_trace(self):
        self.assertEqual(checkpoint("14", AssertionError("secret")), "Cell 14 Exception")
        self.assertEqual(checkpoint("14", ValueError("secret")), "Cell 14 ValueError")

    def test_trace_depth_is_bounded(self):
        def recursive(n):
            if n:
                return recursive(n - 1)
            raise RuntimeError("hidden")

        try:
            recursive(10)
        except RuntimeError as error:
            result = checkpoint("14", error)
        self.assertEqual(result.count("recursive:"), 3)
        self.assertEqual(result.count(" > "), 2)
        self.assertNotIn("hidden", result)
