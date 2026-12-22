"""Summarize one observed result per acceptance example. This demo writes nothing."""

import argparse


def summarize(results: list[str]) -> str:
    if not results or any(item not in {"pass", "fail"} for item in results):
        return "Unverified. Obtain the missing evidence."
    if "fail" not in results:
        return "Already satisfied. Leave the program unchanged."
    if "pass" in results:
        return "Partially satisfied. Preserve the working cases."
    return "Reproduced failure. Investigate before editing."


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", nargs="+", choices=("pass", "fail", "unknown"))
    results = parser.parse_args().results
    print(summarize(results))
    return 0 if all(item == "pass" for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
