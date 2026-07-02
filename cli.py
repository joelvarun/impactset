"""Command-line entry point: select tests for a change set in a real repository.

Usage:
  python cli.py --root PATH --changed pkg.mod_a pkg.mod_b

It parses the package at PATH into an import graph, maps test files to the
modules they import, and prints the tests whose static cover intersects the
changed modules. This is the static_tia strategy running on real code; the
co-change refinement needs a commit-failure history, which the demo supplies
synthetically.
"""

import argparse

from impactset import TestSelector
from impactset.pyimports import build_graph_from_package


def main():
    ap = argparse.ArgumentParser(description="Select tests impacted by a change.")
    ap.add_argument("--root", required=True, help="path to the package source tree")
    ap.add_argument("--changed", nargs="+", required=True,
                    help="changed module names, for example impactset.selector")
    args = ap.parse_args()

    graph, test_entries = build_graph_from_package(args.root)
    if not test_entries:
        print("no test modules found under", args.root)
        return

    selector = TestSelector(graph, test_entries)
    result = selector.static_tia(set(args.changed))
    total = len(test_entries)
    print(f"changed: {', '.join(args.changed)}")
    print(f"selected {len(result.selected)} of {total} tests "
          f"({result.fraction(total)*100:.1f}% of suite):")
    for t in sorted(result.selected):
        print(f"  {t}")


if __name__ == "__main__":
    main()
