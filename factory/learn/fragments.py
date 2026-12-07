"""Split a request into numbered parts. Code does the splitting, not a model."""
import re

# "between X and Y" joins two values, so its "and" must not split the request.
BETWEEN_AND = re.compile(r"(\bbetween\b[^,;.]*?)\band\b", re.IGNORECASE)
SPLIT = re.compile(r",|;|\band\b|\bwhere\b|\bso that\b", re.IGNORECASE)
PROTECTED_AND = "&"


def split_request(request):
    protected = BETWEEN_AND.sub(lambda m: m.group(1) + PROTECTED_AND, request)
    parts = [p.strip(" .").replace(PROTECTED_AND, "and") for p in SPLIT.split(protected)]
    return [p for p in parts if p]