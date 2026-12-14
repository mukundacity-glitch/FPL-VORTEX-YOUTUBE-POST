import unittest
from day2.ownership_attack import NARRATED, VISIBLE, validate_rows


class OwnershipPresentationTests(unittest.TestCase):
    def test_complete_panels(self):
        self.assertEqual((VISIBLE, NARRATED), (10, 3))
        left = [{"id": i} for i in range(1, 11)]
        right = [{"id": i} for i in range(11, 21)]
        validate_rows(left, right)
        with self.assertRaises(ValueError):
            validate_rows(left, right[:-1])
        with self.assertRaises(ValueError):
            validate_rows(left, right[:-1] + [left[0]])
