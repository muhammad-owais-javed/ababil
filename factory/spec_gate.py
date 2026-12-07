"""Deterministic structure gate for specs. Code decides pass or fail, not a model."""
import re

REQUIREMENT = re.compile(r"^(\d+)\.\s+\S", re.MULTILINE)


def check_spec(text):
    problems = []
    if not re.search(r"^# .+", text, re.MULTILINE):
        problems.append("missing a title line starting with '# '")
    numbers = [int(n) for n in REQUIREMENT.findall(text)]
    if len(numbers) < 3:
        problems.append(f"need at least 3 numbered requirements, found {len(numbers)}")
    elif numbers != list(range(1, len(numbers) + 1)):
        problems.append("requirement numbers must run 1, 2, 3 in order")
    if "acceptance" not in text.lower():
        problems.append("missing acceptance criteria under each requirement")
    return problems