"""Sample data shared by the Learn tests."""
import json

REQUEST = "a small web page where a user adds and deletes expenses"
FRAGMENTS = ["a small web page", "a user adds", "deletes expenses"]

ONE_PART_REQUEST = "a page that counts words in a pasted paragraph"
ONE_PART_FRAGMENTS = ["a page that counts words in a pasted paragraph"]

GOOD = """# Expense tracker

A small page where a user records expenses.

1. Users can add an expense with an amount and a label.
Acceptance:
- Adding an expense shows it in the list.
2. Users can delete an expense.
Acceptance:
- Deleting an expense removes its row.
3. The page shows the total.
Acceptance:
- The total equals the sum of all amounts.
"""

ONE_REQ_TEXT = """# Word counter

A page that counts words in pasted text.

1. The page counts the words in pasted text.
Acceptance:
- Pasting a paragraph shows its word count.
"""

GROUPED_AT_END = """# Expense tracker

1. Users can add an expense.
2. Users can delete an expense.
3. The page shows the total.

Acceptance:
- Adding an expense shows it in the list.
- Deleting an expense removes its row.
- The total equals the sum of all amounts.
"""

GOOD_DATA = {
    "title": "Expense tracker",
    "summary": "A small page where a user records expenses.",
    "requirements": [
        {"text": "Users can add an expense.", "sources": [2],
         "acceptance": ["Adding an expense shows it in the list."]},
        {"text": "Users can delete expenses.", "sources": [3],
         "acceptance": ["Deleting an expense removes its row."]},
        {"text": "The app runs as a web page.", "sources": [1],
         "acceptance": ["The app loads in a browser."]},
    ],
}

ONE_DATA = {
    "title": "Word counter",
    "summary": "A page that counts words in pasted text.",
    "requirements": [
        {"text": "The page counts the words in pasted text.", "sources": [1],
         "acceptance": ["Pasting a paragraph shows its word count."]},
    ],
}

BAD = "Here is your spec:\n1. Add expenses\n"


def with_sources(index, sources):
    data = json.loads(json.dumps(GOOD_DATA))
    data["requirements"][index]["sources"] = sources
    return data