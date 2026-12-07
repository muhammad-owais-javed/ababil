"""Learn stage: request -> parts -> JSON spec (schema-enforced) -> gates -> retries."""
import json

from factory.llm import generate
from factory.learn.fragments import split_request
from factory.learn.spec_gate import check_spec, check_traceability, requirement_bounds


class NeedsClarification(Exception):
    """Raised when the request has no clear parts to work from."""

    def __init__(self, question):
        super().__init__(question)
        self.question = question


def spec_schema(min_requirements):
    return {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "summary": {"type": "string"},
            "requirements": {
                "type": "array",
                "minItems": min_requirements,
                "items": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string"},
                        "sources": {"type": "array", "items": {"type": "integer"}},
                        "acceptance": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["text", "sources", "acceptance"],
                },
            },
        },
        "required": ["title", "summary", "requirements"],
    }


PROMPT = """You write software specifications.
Turn the request below into a spec. Give it a title and a short summary.
Write between {low} and {high} requirements. Each requirement has:
- "text": a short statement of what the software must do
- "sources": the numbers of the request parts (listed below) that this requirement comes from
- "acceptance": a list of checks that someone could test

Rules:
- Each part belongs to at most one requirement.
- Describe only what the request asks for. Do not add error handling, validation, real-time behaviour, settings, saving, accounts, or other features unless the request names them.
- If the request has one part, write one requirement and keep the spec to that scope.

Request:
{request}

Request parts:
{parts}
"""


def build_prompt(request, parts):
    low, high = requirement_bounds(len(parts))
    numbered = "\n".join(f"{i}. {p}" for i, p in enumerate(parts, start=1))
    return PROMPT.format(low=low, high=high, request=request, parts=numbered)


def render_spec(data, parts):
    lines = [f"# {data['title'].strip()}", "", data["summary"].strip(), ""]
    for i, req in enumerate(data["requirements"], start=1):
        quoted = "; ".join(parts[s - 1] for s in req["sources"])
        lines.append(f"{i}. {req['text'].strip()}")
        lines.append(f'Source: "{quoted}"')
        lines.append("Acceptance:")
        lines.extend(f"- {a.strip()}" for a in req["acceptance"])
        lines.append("")
    return "\n".join(lines)


def write_spec(request, max_attempts=3, generator=generate):
    parts = split_request(request)
    if not parts:
        raise NeedsClarification(
            "I could not find anything the software should do. "
            "Please describe what it should do, for example: 'a page where a user ...'."
        )
    low, _ = requirement_bounds(len(parts))

    feedback = ""
    for attempt in range(1, max_attempts + 1):
        prompt = build_prompt(request, parts)
        if feedback:
            prompt += f"\nYour previous answer failed these checks: {feedback}\nFix them.\n"
        raw = generator("spec", prompt, schema=spec_schema(low))
        try:
            data = json.loads(raw)
            problems = check_traceability(data["requirements"], parts)
            if not problems:
                text = render_spec(data, parts)
                problems = check_spec(text, min_requirements=low)
        except (json.JSONDecodeError, KeyError, TypeError, AttributeError, IndexError):
            problems = ["reply was not a valid spec object"]
        if not problems:
            return text, attempt
        feedback = "; ".join(problems)
    raise RuntimeError(f"No valid spec after {max_attempts} attempts: {feedback}")