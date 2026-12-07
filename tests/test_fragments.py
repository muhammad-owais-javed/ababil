import unittest

from factory.learn.fragments import split_request
from tests.fixtures import REQUEST


class SplitRequestTests(unittest.TestCase):
    def test_splits_on_where_and_and(self):
        self.assertEqual(
            split_request(REQUEST),
            ["a small web page", "a user adds", "deletes expenses"],
        )

    def test_one_clause_request_stays_one_part(self):
        self.assertEqual(
            split_request("a page that counts words in a pasted paragraph"),
            ["a page that counts words in a pasted paragraph"],
        )

    def test_keeps_between_and_together(self):
        self.assertEqual(
            split_request("a page that converts a temperature between Celsius and Fahrenheit"),
            ["a page that converts a temperature between Celsius and Fahrenheit"],
        )

    def test_keeps_short_parts(self):
        self.assertEqual(
            split_request("a todo app, Fahrenheit, a bookmark manager"),
            ["a todo app", "Fahrenheit", "a bookmark manager"],
        )

    def test_empty_request_gives_no_parts(self):
        self.assertEqual(split_request("  . "), [])


if __name__ == "__main__":
    unittest.main()