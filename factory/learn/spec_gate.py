"""Deterministic gates for specs. Code decides pass or fail, not a model."""
import re

MIN_REQUIREMENTS = 3
MIN_SOURCE_WORDS = 2
REQUIREMENT = re.compile(r"^(\d+)\.\s+\S", re.MULTILINE)


def check_spec(text):
    problems = []
    if not re.search(r"^# .+", text, re.MULTILINE):
        problems.append("missing a title line starting with '# '")

    matches = list(REQUIREMENT.finditer(text))
    numbers = [int(m.group(1)) for m in matches]

    if len(numbers) < MIN_REQUIREMENTS:
        problems.append(
            f"need at least {MIN_REQUIREMENTS} numbered requirements, found {len(numbers)}"
        )
        return problems
    if numbers != list(range(1, len(numbers) + 1)):
        problems.append("requirement numbers must run 1, 2, 3 in order")
        return problems

    # Each requirement's block runs from its number to the next requirement (or the end).
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        block = text[match.end():end]
        if "acceptance" not in block.lower() or "- " not in block:
            problems.append(
                f"requirement {numbers[i]} has no acceptance criteria under it "
                "(write them as bullet points)"
            )
    return problems


def _normalize(s):
    return " ".join(s.lower().split()).strip(" .,;:!?\"'")


def check_traceability(requirements, request):
    """Each requirement must quote a phrase of real words that appears in the request."""
    problems = []
    request_norm = _normalize(request)
    for i, req in enumerate(requirements, start=1):
        source = _normalize(req.get("source", ""))
        if not source:
            problems.append(f"requirement {i} has no source phrase from the request")
        elif len(source.split()) < MIN_SOURCE_WORDS:
            problems.append(
                f"requirement {i} source {req['source']!r} must be at least "
                f"{MIN_SOURCE_WORDS} words"
            )
        elif source not in request_norm:
            problems.append(f"requirement {i} source {req['source']!r} is not in the request")
    return problems