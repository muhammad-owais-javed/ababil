"""Learn stage: turn a request into a spec, retrying until the gate passes."""
import sys

from factory.llm import generate
from factory.spec_gate import check_spec

PROMPT = """You write software specifications.
Turn the request below into a markdown spec with:
- a title line starting with "# "
- a short summary paragraph
- numbered requirements "1. ", "2. ", in order
- under each requirement, a line "Acceptance:" followed by testable bullet points ("- ")
Output only the spec. No preamble.

Request:
{request}
"""


def write_spec(request, max_attempts=3, generator=generate):
    feedback = ""
    for attempt in range(1, max_attempts + 1):
        prompt = PROMPT.format(request=request)
        if feedback:
            prompt += (f"\nYour previous answer failed these checks: {feedback}\n"
                       "Fix them and output the full spec again.\n")
        text = generator("spec", prompt)
        problems = check_spec(text)
        if not problems:
            return text, attempt
        feedback = "; ".join(problems)
    raise RuntimeError(f"No valid spec after {max_attempts} attempts: {feedback}")


if __name__ == "__main__":
    spec, attempt = write_spec(" ".join(sys.argv[1:]))
    print(spec)
    print(f"\n(passed the structure gate on attempt {attempt})")