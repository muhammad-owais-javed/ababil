"""Deterministic gates for specs. Code decides pass or fail, not a model."""
import re

TARGET_REQUIREMENTS = 3  # used when the request has at least this many parts
REQUIREMENT = re.compile(r"^(\d+)\.\s+\S", re.MULTILINE)


def requirement_bounds(part_count):
    """A spec has between min(3, parts) and parts requirements. Each part is used once."""
    return min(TARGET_REQUIREMENTS, part_count), part_count


def check_spec(text, min_requirements=TARGET_REQUIREMENTS):
    problems = []
    if not re.search(r"^# .+", text, re.MULTILINE):
        problems.append("missing a title line starting with '# '")

    matches = list(REQUIREMENT.finditer(text))
    numbers = [int(m.group(1)) for m in matches]

    if len(numbers) < min_requirements:
        problems.append(
            f"need at least {min_requirements} numbered requirement(s), found {len(numbers)}"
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


def check_traceability(requirements, fragments):
    """Each requirement names parts of the request by number. Each part is used once."""
    problems = []
    used = {}  # part number -> requirement number that owns it
    for i, req in enumerate(requirements, start=1):
        ids = req.get("sources")
        if not isinstance(ids, list) or not ids:
            problems.append(f"requirement {i} must name at least one request part number")
            continue
        for fid in ids:
            if not isinstance(fid, int) or not 1 <= fid <= len(fragments):
                problems.append(f"requirement {i} names part {fid!r}, which does not exist")
            elif used.get(fid) == i:
                problems.append(f"requirement {i} lists part {fid} twice")
            elif fid in used:
                problems.append(
                    f"part {fid} is used by requirement {used[fid]} and requirement {i}; "
                    "each part belongs to one requirement"
                )
            else:
                used[fid] = i
    return problems