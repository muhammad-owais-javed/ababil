import unittest

from factory.learn import write_spec
from factory.spec_gate import check_spec

GOOD = """# Expense tracker

A small page where a user records expenses.

1. Users can add an expense with an amount and a label.
Acceptance:
- Adding an expense shows it in the list.
2. Users can delete an expense.
Acceptance:
- Deleting an expense removes its row.
3. The page shows the total.
Acceptance:
- The total equals the sum of all amounts.
"""

BAD = "Here is your spec:\n1. Add expenses\n"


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

    def test_missing_acceptance_fails(self):
        self.assertTrue(any("acceptance" in p for p in check_spec(GOOD.replace("Acceptance:", "Notes:").replace("acceptance", ""))))


class WriteSpecTests(unittest.TestCase):
    def test_retries_until_the_gate_passes(self):
        replies = iter([BAD, GOOD])
        text, attempt = write_spec("expenses", generator=lambda role, prompt: next(replies))
        self.assertEqual(attempt, 2)
        self.assertEqual(check_spec(text), [])

    def test_gives_up_after_max_attempts(self):
        with self.assertRaises(RuntimeError):
            write_spec("expenses", max_attempts=2, generator=lambda role, prompt: BAD)


if __name__ == "__main__":
    unittest.main()