import unittest

from checker import Verdict, check
from examples import EXAMPLES


class CheckerTests(unittest.TestCase):
    def test_example_cases(self):
        expected = {
            "supported": [
                Verdict(
                    "You can freeze your bike-share membership once per billing cycle.",
                    "supported",
                    "You can freeze your bike-share membership once per billing cycle.",
                ),
            ],
            "unsupported": [
                Verdict("Unclaimed pottery orders are mailed free of charge.", "unsupported", None),
            ],
            "mixed": [
                Verdict(
                    "The tool library renews loans for 7 days.",
                    "supported",
                    "The tool library renews loans for 7 days.",
                ),
                Verdict("You can renew a loan up to three times.", "unsupported", None),
            ],
        }
        for name, (reference, answer) in EXAMPLES.items():
            with self.subTest(case=name):
                self.assertEqual(check(reference, answer), expected[name])

    def test_conditions_negation_and_numbers_survive_normalization(self):
        reference = (
            "- Returns are free if the seal is intact.\n"
            "- Expedited shipping is not refundable.\n"
            "- Store credit expires after 12.5 months."
        )
        answer = (
            "1. Returns are free.\n"
            "2. Expedited shipping is refundable.\n"
            "3. Store credit expires after 125 months.\n"
            "4. returns are free if the seal\n   is intact"
        )
        self.assertEqual(
            check(reference, answer),
            [
                Verdict("Returns are free.", "unsupported", None),
                Verdict("Expedited shipping is refundable.", "unsupported", None),
                Verdict("Store credit expires after 125 months.", "unsupported", None),
                Verdict(
                    "returns are free if the seal is intact",
                    "supported",
                    "Returns are free if the seal is intact.",
                ),
            ],
        )
