"""Sample data shared by the Learn tests."""
import json

REQUEST = "a small web page where a user adds and deletes expenses"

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
        {"text": "Users can add an expense.", "source": "a user adds",
         "acceptance": ["Adding an expense shows it in the list."]},
        {"text": "Users can delete expenses.", "source": "deletes expenses",
         "acceptance": ["Deleting an expense removes its row."]},
        {"text": "The app runs as a web page.", "source": "a small web page",
         "acceptance": ["The app loads in a browser."]},
    ],
}

BAD = "Here is your spec:\n1. Add expenses\n"


def with_source(index, source):
    data = json.loads(json.dumps(GOOD_DATA))
    data["requirements"][index]["source"] = source
    return data