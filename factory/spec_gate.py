"""Deterministic structure gate for specs. Code decides pass or fail, not a model."""
import re

REQUIREMENT = re.compile(r"^(\d+)\.\s+\S", re.MULTILINE)


def check_spec(text):
    problems = []
    if not re.search(r"^# .+", text, re.MULTILINE):
        problems.append("missing a title line starting with '# '")

    matches = list(REQUIREMENT.finditer(text))
    numbers = [int(m.group(1)) for m in matches]

    if len(numbers) < 3:
        problems.append(f"need at least 3 numbered requirements, found {len(numbers)}")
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