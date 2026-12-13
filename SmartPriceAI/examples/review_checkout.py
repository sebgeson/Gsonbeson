"""Read reviewed checkout evidence from JSON and emit a live-comparison report."""
import argparse
import json
from pathlib import Path

from src.checkout_validation import report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    evidence = json.loads(args.input.read_text(encoding="utf-8"))
    print(json.dumps(report(evidence["case"], evidence["observations"]), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
