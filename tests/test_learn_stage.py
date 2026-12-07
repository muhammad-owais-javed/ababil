import json
import unittest

from factory.learn.spec_gate import check_spec
from factory.learn.stage import (
    NeedsClarification, build_prompt, render_spec, spec_schema, write_spec,
)
from tests.fixtures import (
    BAD, FRAGMENTS, GOOD_DATA, ONE_DATA, ONE_PART_FRAGMENTS, ONE_PART_REQUEST,
    REQUEST, with_sources,
)


class RenderTests(unittest.TestCase):
    def test_rendered_spec_passes_gate(self):
        self.assertEqual(check_spec(render_spec(GOOD_DATA, FRAGMENTS)), [])

    def test_source_line_shows_the_request_part(self):
        self.assertIn('Source: "a user adds"', render_spec(GOOD_DATA, FRAGMENTS))


class SchemaTests(unittest.TestCase):
    def test_schema_minimum_follows_request_size(self):
        self.assertEqual(spec_schema(1)["properties"]["requirements"]["minItems"], 1)


class WriteSpecTests(unittest.TestCase):
    def test_prompt_lists_numbered_parts(self):
        prompt = build_prompt(REQUEST, FRAGMENTS)
        self.assertIn("between 3 and 3 requirements", prompt)
        self.assertIn("1. a small web page", prompt)

    def test_one_part_request_gives_one_requirement(self):
        calls = []

        def fake(role, prompt, schema):
            calls.append((prompt, schema))
            return json.dumps(ONE_DATA)

        text, attempt = write_spec(ONE_PART_REQUEST, generator=fake)
        prompt, schema = calls[0]
        self.assertEqual(attempt, 1)
        self.assertIn("between 1 and 1 requirements", prompt)
        self.assertEqual(schema["properties"]["requirements"]["minItems"], 1)
        self.assertEqual(check_spec(text, min_requirements=1), [])

    def test_retries_when_a_part_is_shared(self):
        prompts = []
        replies = iter([json.dumps(with_sources(1, [2])), json.dumps(GOOD_DATA)])

        def fake(role, prompt, schema):
            prompts.append(prompt)
            return next(replies)

        text, attempt = write_spec(REQUEST, generator=fake)
        self.assertEqual(attempt, 2)
        self.assertEqual(check_spec(text), [])
        self.assertIn("used by requirement 1", prompts[1])

    def test_invalid_json_counts_as_a_failed_attempt(self):
        replies = iter(["not json", json.dumps(GOOD_DATA)])
        text, attempt = write_spec(REQUEST, generator=lambda role, prompt, schema: next(replies))
        self.assertEqual(attempt, 2)

    def test_gives_up_after_max_attempts(self):
        with self.assertRaises(RuntimeError):
            write_spec(REQUEST, max_attempts=2, generator=lambda role, prompt, schema: BAD)

    def test_empty_request_asks_for_clarification_without_calling_model(self):
        def never_called(role, prompt, schema):
            raise AssertionError("model should not be called for an empty request")

        with self.assertRaises(NeedsClarification):
            write_spec("  . ", generator=never_called)
    
    def test_prompt_forbids_unrequested_features(self):
        self.assertIn("Do not add error handling", build_prompt(REQUEST, FRAGMENTS))


if __name__ == "__main__":
    unittest.main()