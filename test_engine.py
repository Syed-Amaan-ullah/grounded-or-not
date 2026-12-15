"""Behavioral tests for the detailed report and command line."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from checker import evaluate


class VerificationTests(unittest.TestCase):
    def expect(self, policy, answer, verdict):
        results = evaluate(policy, answer).results
        self.assertEqual(len(results), 1)
        result = results[0]
        self.assertEqual(result.verdict, verdict, result)
        self.assertTrue(result.explanation and result.confidence)
        for source in result.evidence:
            self.assertIn(source.quote, policy)
            self.assertGreater(source.line, 0)
        return result

    def test_exact_and_off_topic(self):
        self.expect("Shipping is free.", "Shipping is free.", "SUPPORTED")
        self.expect("Shipping is free.", "Mars has two moons.", "UNSUPPORTED")

    def test_roles_are_ordered(self):
        self.expect("Members pay vendors.", "Vendors pay members.", "UNSUPPORTED")

    def test_units(self):
        for first, second in [("one week", "7 days"), ("two weeks", "14 days"),
                              ("24 hours", "1 day"), ("48 hours", "two days")]:
            self.expect("The trial lasts " + first, "The trial lasts " + second, "SUPPORTED")
        for first, second in [("one month", "30 days"), ("365 days", "1 year"),
                              ("7 business days", "3 days"), ("7 working days", "7 calendar days"),
                              ("1.5 weeks", "1.35 days"), ("up to 7 days", "exactly 7 days")]:
            self.assertNotEqual(evaluate("Refunds take " + first, "Refunds take " + second)
                                .results[0].verdict, "SUPPORTED")

    def test_explicit_values(self):
        for template, old, new in [
            ("The fee is {}.", "$10", "$11"), ("The rate is {}.", "10%", "20%"),
            ("The deadline is {}.", "2026-03-01", "2026-03-02"),
            ("Each box contains {} kits.", "3", "4"),
            ("The trial lasts {}.", "14 days", "3 weeks"),
            ("The minimum age is {}.", "18", "21"),
        ]:
            self.expect(template.format(old), template.format(new), "CONTRADICTED")

    def test_opposites(self):
        for left, right in [
            ("Members can cancel", "Members cannot cancel"),
            ("Delivery is free", "Delivery is not free"),
            ("ID is required", "ID is optional"),
            ("Cancel before dispatch", "Cancel after dispatch"),
            ("Pay within 7 days", "Pay after 7 days"),
            ("Age must be more than 18", "Age must be less than 18"),
            ("Refunds are available only for defective products", "All products are eligible for refunds"),
        ]:
            self.assertTrue(self.expect(left, right, "CONTRADICTED").contradicting_portions)

    def test_modality(self):
        for left, right in [("must", "may"), ("at least", "at most")]:
            self.assertNotEqual(evaluate("Pay " + left + " $5", "Pay " + right + " $5")
                                .results[0].verdict, "SUPPORTED")

    def test_restrictions(self):
        for left, right in [
            ("Unopened kits can be exchanged within 14 days", "Kits can be exchanged within 14 days"),
            ("Customers can cancel orders before dispatch", "Customers can cancel orders"),
            ("Returns are free", "Returns are free only if paid online"),
            ("Returns are free if sealed and unused", "Returns are free if sealed"),
            ("Shipping is free except for islands", "Shipping is free"),
        ]:
            self.assertTrue(self.expect(left, right, "PARTIALLY_SUPPORTED").unsupported_portions)

    def test_heading_path(self):
        policy = "# Membership\n## Premium Members\n\n- Refunds take 30 days.\n## Standard Members\n- Refunds take 14 days."
        result = self.expect(policy, "Refunds take 30 days.", "INSUFFICIENT_CONTEXT")
        self.assertEqual(result.evidence[0].headings, ("Membership", "Premium Members"))
        self.assertEqual(result.evidence[0].line, 4)
        self.assertEqual(len(result.evidence), 2)
        self.expect(policy, "For Premium Members, refunds take 30 days.", "SUPPORTED")

    def test_universal_scope(self):
        policy = ("## Premium Members\nPremium members can request refunds within 30 days.\n"
                  "## Standard Members\nStandard members can request refunds within 14 days.")
        self.assertNotEqual(evaluate(policy, "All members can request refunds within 30 days.")
                            .results[0].verdict, "SUPPORTED")

    def test_conflict(self):
        for other in ["The fee is $8.", "The fee is not $5."]:
            result = self.expect("The fee is $5. " + other, "The fee is $5.", "INSUFFICIENT_CONTEXT")
            self.assertEqual(len(result.evidence), 2)
            self.assertIn("conflict", result.explanation.lower())

    def test_table(self):
        policy = "| Plan | Fee |\n|---|---|\n| Gold | $10 |\n| Basic | $5 |"
        self.expect(policy, "Gold fee is $10.", "SUPPORTED")
        self.expect(policy, "Basic fee is $10.", "CONTRADICTED")

    def test_claim_dependencies(self):
        text = "Customers can return unopened products within 14 days and receive refunds within 7 business days."
        results = evaluate(text, text).results
        self.assertEqual(len(results), 4)
        for result in results:
            self.assertEqual(result.verdict, "SUPPORTED")
            self.assertEqual(result.original, text)
        self.assertTrue(results[1].depends_on)

    def test_segmentation(self):
        text = "1. Returns are free and shipping is slow; fees apply.\n- Dogs bark."
        results = evaluate("Returns are free. Dogs bark.", text).results
        self.assertEqual([r.verdict for r in results],
                         ["SUPPORTED", "UNSUPPORTED", "UNSUPPORTED", "SUPPORTED"])

    def test_local_omissions(self):
        policy = ("Returns are allowed within 30 days. Products must be unused. "
                  "Original packaging is required.\n\nPayment must be online.")
        answer = "Returns are allowed within 30 days."
        self.assertFalse(evaluate(policy, answer).omissions)
        report = evaluate(policy, answer, check_omissions=True)
        self.assertEqual([s.quote for s in report.omissions],
                         ["Products must be unused.", "Original packaging is required."])
        self.assertEqual(report.results[0].verdict, "PARTIALLY_SUPPORTED")
        self.assertFalse(evaluate(policy, policy, check_omissions=True).omissions)

    def test_separate_exception(self):
        self.expect("Delivery is free. This excludes islands.", "Delivery is free.", "PARTIALLY_SUPPORTED")

    def test_independent_facets(self):
        policy = "Customers can return unopened products within 14 days."
        answer = "Customers can return unopened products within 3 days."
        results = evaluate(policy, answer).results
        self.assertEqual([r.verdict for r in results[:2]], ["SUPPORTED", "SUPPORTED"])
        self.assertNotEqual(results[2].verdict, "SUPPORTED")

    def test_nested_geography(self):
        policy = "# Canada\n## Premium members\n\nDelivery is free."
        self.expect(policy, "For Premium members, delivery is free.", "INSUFFICIENT_CONTEXT")

    def test_conflicting_limits(self):
        policy = "Refunds take 7 days. Refunds take 14 days."
        self.expect(policy, "Refunds take 3 days.", "INSUFFICIENT_CONTEXT")

    def test_prior_condition(self):
        policy = "Only for premium accounts. Delivery is free."
        self.expect(policy, "Delivery is free.", "PARTIALLY_SUPPORTED")

    def test_negation_without_content_terms(self):
        self.expect("It is required.", "It is optional.", "INSUFFICIENT_CONTEXT")
        self.expect("ID is optional.", "ID is required.", "CONTRADICTED")

    def test_exception_and_conflict(self):
        policy = "Returns are free. Returns are not free for unopened kits."
        self.assertNotEqual(evaluate(policy, "Returns are free.").results[0].verdict, "SUPPORTED")

    def test_date_is_scope(self):
        self.assertNotEqual(evaluate("In 2025 the fee is $5.", "In 2026 the fee is $5.")
                            .results[0].verdict, "CONTRADICTED")

    def test_list_and_quote_fidelity(self):
        text = "  - Returns are free if the seal\r\n    is intact."
        self.expect(text, "Returns are free if the seal is intact.", "SUPPORTED")

    def test_separate_ineligibility(self):
        self.expect("Returns are free. Sale items are not eligible.",
                    "Returns are free.", "PARTIALLY_SUPPORTED")

    def test_mixed_clocks(self):
        self.expect("Refunds take 7 days. Refunds take 7 business days.",
                    "Refunds take 7 days.", "INSUFFICIENT_CONTEXT")

    def test_shared_subject_cannot_drop_dependency(self):
        text = "Customers can return unopened products within 14 days and receive refunds within 7 business days."
        result = evaluate(text, "Customers can receive refunds within 7 business days.").results[0]
        self.assertNotEqual(result.verdict, "SUPPORTED")
        self.assertEqual(evaluate(text, text).results[-1].depends_on, [1])

    def test_specific_missing_words(self):
        result = self.expect("Unopened kits can be exchanged within 14 days.",
                             "Kits can be exchanged within 14 days.", "PARTIALLY_SUPPORTED")
        self.assertIn("Unopened", result.unsupported_portions)

    def test_no_mixing_adjacent_requirements(self):
        self.expect("Returns are free. Passwords must have 8 characters.",
                    "Returns are free.", "SUPPORTED")

    def test_positive_and_negative_modals(self):
        self.expect("Customers must pay.", "Customers must not pay.", "CONTRADICTED")
        self.expect("Customers may cancel.", "Customers must cancel.", "UNSUPPORTED")

    def test_condition_scope_in_amount(self):
        self.assertNotEqual(evaluate("The fee is $10 for orders above $50.",
                                    "The fee is $10 for orders above $40.").results[0].verdict,
                            "CONTRADICTED")

    def test_numeric_precision(self):
        self.expect("The fee is $10.00.", "The fee is $10.", "SUPPORTED")
        self.expect("The fee is $1,200.", "The fee is $1200.", "SUPPORTED")
        self.assertNotEqual(evaluate("The fee is $10.", "The fee is 10%.").results[0].verdict,
                            "SUPPORTED")

    def test_facet_cannot_substitute_duration_for_condition(self):
        results = evaluate("Customers can return unopened kits.",
                           "Customers can return kits within 14 days.").results
        self.assertFalse(any(r.verdict == "SUPPORTED" for r in results))

    def test_conditional_conflict(self):
        policy = "The fee is $5 if paid online. The fee is $8 if paid online."
        self.expect(policy, "The fee is $5 if paid online.", "INSUFFICIENT_CONTEXT")

    def test_omitted_condition_is_not_false(self):
        result = self.expect("Returns are free if unused.", "Returns are free.", "PARTIALLY_SUPPORTED")
        self.assertFalse(result.contradicting_portions)

    def test_bound_changes_have_detail(self):
        result = self.expect("Pay within 7 days.", "Pay within 3 days.", "INSUFFICIENT_CONTEXT")
        self.assertTrue(result.unsupported_portions)

    def test_empty(self):
        self.expect("", "Delivery is free.", "INSUFFICIENT_CONTEXT")
        self.assertEqual(evaluate("Hello", "").results, [])


class CommandTests(unittest.TestCase):
    def test_files(self):
        with tempfile.TemporaryDirectory() as folder:
            policy = Path(folder, "policy.txt")
            answer = Path(folder, "answer.txt")

            def run(*args):
                return subprocess.run([sys.executable, str(Path(__file__).with_name("checker.py")),
                                       str(policy), str(answer), *args], capture_output=True, text=True)

            self.assertEqual(run().returncode, 2)
            policy.write_text("Delivery is free.", encoding="utf8")
            for data in (b"", b"\xff", b"x\x00y"):
                answer.write_bytes(data)
                error = run()
                self.assertEqual(error.returncode, 2)
                self.assertFalse(error.stdout)
                self.assertNotIn("Traceback", error.stderr)
            answer.write_text("Delivery is not free.", encoding="utf8")
            self.assertEqual(run("--strict").returncode, 1)
            self.assertIn("CONTRADICTED", run("--format", "text", "--verbose").stdout)
            report = json.loads(run("--format", "json", "--check-omissions").stdout)
            self.assertEqual(report["results"][0]["verdict"], "CONTRADICTED")
            answer.write_text("Delivery is free.", encoding="utf8")
            self.assertEqual(run("--strict").returncode, 0)
