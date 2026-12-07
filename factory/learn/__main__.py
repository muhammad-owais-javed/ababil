"""Command-line entry: python -m factory.learn "a request in plain words" """
import sys

from factory.learn.stage import write_spec

if __name__ == "__main__":
    spec, attempt = write_spec(" ".join(sys.argv[1:]))
    print(spec)
    print(f"\n(passed the structure gate on attempt {attempt})")