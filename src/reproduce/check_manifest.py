"""check_manifest.py - compare a run's results_manifest.csv with the committed one.

Number rows: every field must match (numeric fields within the same relative tolerance,
1e-9, used for tables in compare.py). Figure rows: every field except the SHA-256 hash
fields ('rerun', 'rerun_full'), because PNG bytes depend on installed fonts and platform;
figure hashes are reported as a warning by run_all.sh instead.

Usage: python src/reproduce/check_manifest.py <run>/results_manifest.csv results/results_manifest.csv
Exit status 1 if any compared field differs.
"""
import csv
import math
import sys

TOL = 1e-9
FIGURE_HASH_FIELDS = {"rerun", "rerun_full"}


def same(a, b):
    """Equal as text, or as numbers within TOL."""
    if a == b:
        return True
    try:
        return math.isclose(float(a), float(b), rel_tol=TOL, abs_tol=TOL)
    except ValueError:
        return False


def main(new_path, old_path):
    new = list(csv.DictReader(open(new_path, encoding="utf-8")))
    old = list(csv.DictReader(open(old_path, encoding="utf-8")))
    problems = []
    if [r["id"] for r in new] != [r["id"] for r in old]:
        problems.append("rows differ (ids or order)")
    else:
        for n, o in zip(new, old):
            skip = FIGURE_HASH_FIELDS if o["kind"] == "figure" else set()
            for field in o:
                if field not in skip and not same(n.get(field, ""), o[field]):
                    problems.append(f"{o['id']}: {field} {n.get(field)!r} vs committed {o[field]!r}")
    numbers = sum(r["kind"] == "number" for r in old)
    figures = sum(r["kind"] == "figure" for r in old)
    if problems:
        print(f"results_manifest.csv DIFFERS from results/ ({len(problems)} fields):")
        for p in problems[:10]:
            print("   ", p)
        return 1
    print(f"results_manifest.csv matches results/: {numbers} number rows, "
          f"{figures} figure rows (hash fields excluded)")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
