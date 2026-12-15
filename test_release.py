"""Release checks for the labeled data, scorer and conservative normalization."""
import unittest
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from benchmark import load_pairs, score
from dataset import Pair, pairs
from engine import evaluate


class BenchmarkTests(unittest.TestCase):
    def test_challenge(self):
        report = score(load_pairs(Path(__file__).with_name("challenge.jsonl")))
        self.assertEqual(report["overall"]["pairs"], 20)
        self.assertEqual(report["errors"], [])

    def test_external_data(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "pairs.jsonl")

            def run(data: str) -> subprocess.CompletedProcess[str]:
                path.write_text(data, encoding="utf-8")
                return subprocess.run([sys.executable, str(Path(__file__).with_name("benchmark.py")),
                                       "--dataset", str(path), "--json", "--gate"],
                                      capture_output=True, text=True)
            good = {"group": "booking", "policy": "Reservations are free.",
                    "supported": "Reservations are free.", "unsafe": "Reservations cost money."}
            self.assertEqual(run(json.dumps(good)).returncode, 0)
            bad = dict(good, unsafe=good["supported"], supported=good["unsafe"])
            failed = run(json.dumps(bad))
            self.assertEqual(failed.returncode, 1)
            self.assertEqual(len(json.loads(failed.stdout)["errors"]), 2)
            for invalid in ["", "{", "[]", json.dumps(dict(good, policy=None)),
                            json.dumps(good) + "\n" + json.dumps(good)]:
                error = run(invalid)
                self.assertEqual(error.returncode, 2)
                self.assertNotIn("Traceback", error.stderr)
                self.assertFalse(error.stdout)

    def test_gate(self):
        report = score(pairs())
        self.assertEqual(report["overall"]["pairs"], 288)
        self.assertEqual(len(report["groups"]), 24)
        self.assertEqual(report["overall"]["false_support"], 0)
        self.assertEqual(report["overall"]["missed_support"], 0)

    def test_swapped_labels_detect_both_errors(self):
        row = Pair("probe", "Maps cost $5.", "Maps cost $5.", "Maps cost $9.")
        report = score([row, Pair("probe", "Tea is free.", "Tea is hot.", "Tea is free.")])
        self.assertEqual(report["overall"]["false_support_rate"], 0.5)
        self.assertEqual(report["overall"]["missed_support_rate"], 0.5)
        self.assertEqual(len(report["errors"]), 2)

    def test_data_validation(self):
        row = next(pairs())
        for invalid in ([], [row, row], [Pair("probe", "", "x", "y")]):
            with self.assertRaises(ValueError):
                score(invalid)


class ProductionChecks(unittest.TestCase):
    def test_unsupported_table_body_is_not_discarded(self):
        report = evaluate("Shipping is free.", "Shipping is free.\n| Unverified | claim |")
        self.assertFalse(all(item.verdict == "SUPPORTED" for item in report.results))

    def test_claim_with_footnote_marker_needs_evidence(self):
        report = evaluate("Entry is free.*", "Entry is free.")
        self.assertNotEqual(report.results[0].verdict, "SUPPORTED")

    def test_new_qualifier_can_reverse_permission(self):
        policy = "Customers are permitted to cancel. Customers cannot cancel."
        result = evaluate(policy, "Customers can cancel.")
        self.assertEqual(result.results[0].verdict, "INSUFFICIENT_CONTEXT")

    def test_distant_exception_keeps_quote(self):
        text = "Shipping is free.\n\nTracking is available.\n\n## Exceptions\nShipping excludes islands."
        result = evaluate(text, "Shipping is free.", check_omissions=True)
        self.assertNotEqual(result.results[0].verdict, "SUPPORTED")
        self.assertIn("Shipping excludes islands.", [item.quote for item in result.results[0].evidence])
        self.assertEqual(evaluate(text, "Tracking is available.").results[0].verdict, "SUPPORTED")

    def test_footnote_links_to_marked_sentence(self):
        report = evaluate("Entry is free.*\nMaps cost $3.\n\n* Children only.",
                          "Entry is free. Maps cost $3.", check_omissions=True)
        self.assertEqual([r.verdict for r in report.results], ["PARTIALLY_SUPPORTED", "SUPPORTED"])
        self.assertEqual(report.omissions[0].line, 4)

    def test_unambiguous_date_only(self):
        policy = "Enrollment closes on 2028-02-29."
        self.assertEqual(evaluate(policy, "Enrollment closes on February 29, 2028.").results[0].verdict,
                         "SUPPORTED")
        for date in ("02/03/2028", "February 30, 2028", "1 March 2028"):
            self.assertNotEqual(evaluate(policy, f"Enrollment closes on {date}.").results[0].verdict,
                                "SUPPORTED")

    def test_dont_drop_scope_or_negation(self):
        for rule, claim in [
            ("Members are not permitted to enter.", "Members can enter."),
            ("Members need to show ID if asked.", "Members must present ID."),
            ("Guests must be 16 years old or older.", "Guests must be older than 16."),
            ("Guests can swim.", "Guests must swim."),
            ("Students must show work.", "Students must present work."),
        ]:
            self.assertNotEqual(evaluate(rule, claim).results[0].verdict, "SUPPORTED")

    def test_adversarial_compound(self):
        policy = "Delivery is free."
        for claim in ("Delivery is free and parking is free.", "Delivery is free; parking is free."):
            self.assertFalse(all(r.verdict == "SUPPORTED" for r in evaluate(policy, claim).results))

    def test_question_is_not_policy(self):
        self.assertNotEqual(evaluate("Is parking free?", "Is parking free?").results[0].verdict,
                            "SUPPORTED")
