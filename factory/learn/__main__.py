"""Command-line entry: python -m factory.learn "a request in plain words" """
import sys

from factory.learn.stage import NeedsClarification, write_spec

if __name__ == "__main__":
    try:
        spec, attempt = write_spec(" ".join(sys.argv[1:]))
    except NeedsClarification as q:
        print(f"Clarification needed: {q.question}")
        sys.exit(2)
    print(spec)
    print(f"\n(passed the structure gate on attempt {attempt})")