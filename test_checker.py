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
                    "The tool library renews loans for one week.",
                    "supported",
                    "The tool library renews loans for 7 days.",
                ),
                Verdict("You can renew a loan up to three times.", "unsupported", None),
            ],
            "contradicted": [
                Verdict(
                    "The exchange window is three weeks for unopened kits.",
                    "contradicted",
                    "The exchange window is 14 days for unopened kits.",
                ),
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

    def test_duration_rules_keep_qualifiers_and_bounds(self):
        conditional_window = "The exchange window is 14 days if the seal is intact."
        cases = [
            (conditional_window, "The exchange window is two weeks if the seal is intact.", "supported"),
            (conditional_window, "The exchange window is two weeks.", "unsupported"),
            (
                "The exchange window is 14 days for unopened kits.",
                "The exchange window is three weeks for opened kits.",
                "unsupported",
            ),
            (
                "The exchange window is 14 days.",
                "The exchange window is 14 business days.",
                "unsupported",
            ),
            (
                "The exchange window is up to 14 days.",
                "The exchange window is up to 7 days.",
                "unsupported",
            ),
            (
                "Store credit expires after 12.5 weeks.",
                "Store credit expires after 12.35 days.",
                "unsupported",
            ),
            (
                "The trial lasts for twenty one weeks.",
                "The trial lasts for twenty seven days.",
                "unsupported",
            ),
        ]
        for reference, answer, verdict in cases:
            with self.subTest(answer=answer):
                evidence = reference if verdict == "supported" else None
                self.assertEqual(check(reference, answer), [Verdict(answer, verdict, evidence)])
