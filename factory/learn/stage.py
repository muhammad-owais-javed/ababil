"""Learn stage: request -> JSON spec (schema-enforced) -> gates -> retries."""
import json

from factory.llm import generate
from factory.learn.spec_gate import (
    MIN_REQUIREMENTS,
    MIN_SOURCE_WORDS,
    check_spec,
    check_traceability,
)

SPEC_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "summary": {"type": "string"},
        "requirements": {
            "type": "array",
            "minItems": MIN_REQUIREMENTS,
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "source": {"type": "string"},
                    "acceptance": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["text", "source", "acceptance"],
            },
        },
    },
    "required": ["title", "summary", "requirements"],
}

PROMPT = """You write software specifications.
Turn the request below into a spec. Give it a title, a short summary,
and at least {min_requirements} requirements. Each requirement has:
- "text": a short statement of what the software must do
- "source": an exact phrase of at least {min_source_words} words, copied from the request, that this requirement comes from
- "acceptance": a list of checks that someone could test
Do not add any requirement that the request does not ask for.

Request:
{request}
"""


def render_spec(data):
    lines = [f"# {data['title'].strip()}", "", data["summary"].strip(), ""]
    for i, req in enumerate(data["requirements"], start=1):
        lines.append(f"{i}. {req['text'].strip()}")
        lines.append(f'Source: "{req["source"].strip()}"')
        lines.append("Acceptance:")
        lines.extend(f"- {a.strip()}" for a in req["acceptance"])
        lines.append("")
    return "\n".join(lines)


def build_prompt(request):
    return PROMPT.format(
        request=request,
        min_requirements=MIN_REQUIREMENTS,
        min_source_words=MIN_SOURCE_WORDS,
    )


def write_spec(request, max_attempts=3, generator=generate):
    feedback = ""
    for attempt in range(1, max_attempts + 1):
        prompt = build_prompt(request)
        if feedback:
            prompt += f"\nYour previous answer failed these checks: {feedback}\nFix them.\n"
        raw = generator("spec", prompt, schema=SPEC_SCHEMA)
        try:
            data = json.loads(raw)
            text = render_spec(data)
            trace = check_traceability(data["requirements"], request)
        except (json.JSONDecodeError, KeyError, TypeError, AttributeError):
            feedback = "reply was not a valid spec object"
            continue
        problems = trace + check_spec(text)
        if not problems:
            return text, attempt
        feedback = "; ".join(problems)
    raise RuntimeError(f"No valid spec after {max_attempts} attempts: {feedback}")