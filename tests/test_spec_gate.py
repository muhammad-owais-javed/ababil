import unittest

from factory.learn.spec_gate import check_spec, check_traceability
from tests.fixtures import BAD, GOOD, GOOD_DATA, GROUPED_AT_END, REQUEST, with_source


class SpecGateTests(unittest.TestCase):
    def test_good_spec_passes(self):
        self.assertEqual(check_spec(GOOD), [])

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
    def test_sources_from_request_pass(self):
        self.assertEqual(check_traceability(GOOD_DATA["requirements"], REQUEST), [])

    def test_invented_scope_fails(self):
        problems = check_traceability(with_source(2, "shows the total")["requirements"], REQUEST)
        self.assertTrue(any("requirement 3" in p and "not in the request" in p for p in problems))

    def test_missing_source_fails(self):
        reqs = [{"text": "x", "acceptance": ["y"]}]
        self.assertTrue(any("no source" in p for p in check_traceability(reqs, REQUEST)))

    def test_matching_ignores_case_and_spacing(self):
        reqs = [{"text": "x", "source": "  A USER   adds. ", "acceptance": []}]
        self.assertEqual(check_traceability(reqs, REQUEST), [])

    def test_single_word_source_fails(self):
        reqs = [{"text": "x", "source": "adds", "acceptance": []}]
        self.assertTrue(any("at least 2 words" in p for p in check_traceability(reqs, REQUEST)))


if __name__ == "__main__":
    unittest.main()