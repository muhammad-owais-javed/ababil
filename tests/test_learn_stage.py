import json
import unittest

from factory.learn.spec_gate import check_spec
from factory.learn.stage import build_prompt, render_spec, write_spec
from tests.fixtures import BAD, GOOD_DATA, REQUEST, with_source


class RenderTests(unittest.TestCase):
    def test_rendered_structured_spec_passes_gate(self):
        self.assertEqual(check_spec(render_spec(GOOD_DATA)), [])


class WriteSpecTests(unittest.TestCase):
    def test_prompt_asks_for_three_requirements(self):
        self.assertIn("at least 3 requirements", build_prompt(REQUEST))

    def test_retries_when_a_requirement_invents_scope(self):
        prompts = []
        replies = iter([json.dumps(with_source(2, "shows the total")), json.dumps(GOOD_DATA)])

        def fake(role, prompt, schema):
            prompts.append(prompt)
            return next(replies)

        text, attempt = write_spec(REQUEST, generator=fake)
        self.assertEqual(attempt, 2)
        self.assertEqual(check_spec(text), [])
        self.assertIn("is not in the request", prompts[1])

    def test_invalid_json_counts_as_a_failed_attempt(self):
        replies = iter(["not json", json.dumps(GOOD_DATA)])
        text, attempt = write_spec(REQUEST, generator=lambda role, prompt, schema: next(replies))
        self.assertEqual(attempt, 2)

    def test_gives_up_after_max_attempts(self):
        with self.assertRaises(RuntimeError):
            write_spec(REQUEST, max_attempts=2, generator=lambda role, prompt, schema: BAD)


if __name__ == "__main__":
    unittest.main()