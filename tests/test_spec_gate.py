import unittest

from factory.learn.spec_gate import check_spec, check_traceability
from tests.fixtures import (
    BAD, FRAGMENTS, GOOD, GOOD_DATA, GROUPED_AT_END, ONE_REQ_TEXT, with_sources,
)


class SpecGateTests(unittest.TestCase):
    def test_good_spec_passes(self):
        self.assertEqual(check_spec(GOOD), [])

    def test_one_requirement_passes_when_minimum_is_one(self):
        self.assertEqual(check_spec(ONE_REQ_TEXT, min_requirements=1), [])

    def test_one_requirement_fails_the_default_minimum(self):
        self.assertTrue(any("at least 3" in p for p in check_spec(ONE_REQ_TEXT)))

    def test_missing_title_fails(self):
        self.assertTrue(any("title" in p for p in check_spec(GOOD.replace("# ", ""))))

    def test_too_few_requirements_fails(self):
        self.assertTrue(any("at least 3" in p for p in check_spec(BAD)))

    def test_out_of_order_numbers_fail(self):
        out_of_order = GOOD.replace("2. Users can delete", "5. Users can delete")
        self.assertTrue(any("in order" in p for p in check_spec(out_of_order)))

    def test_criteria_grouped_at_end_fail(self):
        problems = check_spec(GROUPED_AT_END)
        self.assertTrue(any("requirement 1" in p for p in problems))

    def test_requirement_without_criteria_fails(self):
        no_criteria_for_two = GOOD.replace(
            "2. Users can delete an expense.\nAcceptance:\n- Deleting an expense removes its row.\n",
            "2. Users can delete an expense.\n",
        )
        self.assertTrue(any("requirement 2" in p for p in check_spec(no_criteria_for_two)))

    def test_label_without_bullets_fails(self):
        label_only = GOOD.replace("- Deleting an expense removes its row.\n", "")
        self.assertTrue(any("requirement 2" in p for p in check_spec(label_only)))


class TraceabilityTests(unittest.TestCase):
    def test_valid_sources_pass(self):
        self.assertEqual(check_traceability(GOOD_DATA["requirements"], FRAGMENTS), [])

    def test_nonexistent_part_fails(self):
        problems = check_traceability(with_sources(0, [9])["requirements"], FRAGMENTS)
        self.assertTrue(any("requirement 1" in p and "does not exist" in p for p in problems))

    def test_non_integer_part_fails(self):
        problems = check_traceability(with_sources(0, ["2"])["requirements"], FRAGMENTS)
        self.assertTrue(any("does not exist" in p for p in problems))

    def test_missing_sources_fails(self):
        reqs = [{"text": "x", "acceptance": ["y"]}]
        self.assertTrue(any("must name" in p for p in check_traceability(reqs, FRAGMENTS)))

    def test_empty_sources_fails(self):
        reqs = [{"text": "x", "sources": [], "acceptance": ["y"]}]
        self.assertTrue(any("must name" in p for p in check_traceability(reqs, FRAGMENTS)))

    def test_part_shared_between_requirements_fails(self):
        problems = check_traceability(with_sources(1, [2])["requirements"], FRAGMENTS)
        self.assertTrue(any("used by requirement 1 and requirement 2" in p for p in problems))

    def test_same_part_listed_twice_fails(self):
        reqs = [{"text": "x", "sources": [2, 2], "acceptance": ["y"]}]
        self.assertTrue(any("twice" in p for p in check_traceability(reqs, FRAGMENTS)))


if __name__ == "__main__":
    unittest.main()