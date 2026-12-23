import unittest

from wc_fh.run_notebook import error_location


class ErrorLocationTests(unittest.TestCase):
    def test_reports_line_numbers_without_message(self):
        try:
            exec(compile("\nraise ValueError('private text')", "<ipython-input-1-abc>", "exec"))
        except ValueError as exc:
            text = error_location(exc)
        self.assertIn(" cell:2", text)
        self.assertNotIn("private", text)


if __name__ == "__main__":
    unittest.main()
