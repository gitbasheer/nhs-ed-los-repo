"""compare.py - check a fresh run_all.sh run against committed results and quoted numbers.

Called by run_all.sh. Three checks:
  1. Results diff: every table/JSON/text file the run produced in pkg/ is compared with
     the committed copy in results/ (tables numerically, JSON field by field, text exactly).
     basheer/derived/ is compared with results/scripts_derived/. Figure files are not
     compared here: the five deck figures are checked by hash in run_all.sh.
  2. Claims: every number in claims.csv (deck + report) is looked up in the
     rerun outputs, rounded half-up to the quoted precision and compared.
  3. Writes compare_shipped.csv and claims_check.csv into the run folder.
Exit status 1 if any claim fails or any table/JSON value differs; figure-only
differences are reported but do not fail the run.
"""
import argparse
import csv
import hashlib
import json
import math
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pandas as pd

TOL = 1e-9                                  # relative tolerance for numeric equality
# Fields expected to change between runs (dates, environment); reported, never failed.
VOLATILE_JSON = {"analysis_date", "versions", "python", "platform"}
SKIP_SUFFIX = {".py"}                       # code was copied, not produced by the run
FIGURE_SUFFIX = {".png", ".pdf", ".svg"}    # analysis-script figures are not committed
RECORD_FILES = {"results_manifest.csv"}     # written by make_manifest.py, checked in run_all.sh


def sha(path):
    """SHA-256 of a file's bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def flatten(obj, prefix=""):
    """Turn nested JSON into {'a.b.0': value} so two files can be compared key by key."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            out.update(flatten(v, f"{prefix}{k}."))
        return out
    if isinstance(obj, list):
        out = {}
        for i, v in enumerate(obj):
            out.update(flatten(v, f"{prefix}{i}."))
        return out
    return {prefix[:-1]: obj}


def close(a, b):
    """Numeric equality within TOL; NaN equals NaN; otherwise exact equality."""
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if math.isnan(a) and math.isnan(b):
            return True
        return math.isclose(a, b, rel_tol=TOL, abs_tol=TOL)
    return a == b


def compare_csv(new, old):
    """Return (status, detail) for two CSV tables."""
    a = pd.read_csv(new, encoding="utf-8-sig", low_memory=False)
    b = pd.read_csv(old, encoding="utf-8-sig", low_memory=False)
    if list(a.columns) != list(b.columns):
        return "DIFFERENT", f"columns differ: {set(a.columns) ^ set(b.columns)}"
    if a.shape != b.shape:
        return "DIFFERENT", f"shape {a.shape} vs shipped {b.shape}"
    worst, where = 0.0, ""
    for col in a.columns:
        x, y = a[col], b[col]
        if pd.api.types.is_bool_dtype(x) or pd.api.types.is_bool_dtype(y):
            if not x.astype(str).equals(y.astype(str)):
                return "DIFFERENT", f"{col}: true/false values differ"
        elif pd.api.types.is_numeric_dtype(x) and pd.api.types.is_numeric_dtype(y):
            diff = (x - y).abs() / y.abs().clip(lower=1)
            both_nan = x.isna() & y.isna()
            if (x.isna() != y.isna()).any():
                return "DIFFERENT", f"{col}: missing values differ"
            m = diff[~both_nan].max() if (~both_nan).any() else 0.0
            if m > worst:
                worst, where = m, col
        elif not x.astype(str).equals(y.astype(str)):
            n = int((x.astype(str) != y.astype(str)).sum())
            return "DIFFERENT", f"{col}: {n} text values differ"
    if worst > TOL:
        return "DIFFERENT", f"max relative diff {worst:.3g} in {where}"
    return "MATCH", f"{a.shape[0]} rows; max relative diff {worst:.1g}"


def compare_json(new, old):
    """Return (status, detail) for two JSON files; volatile keys only noted."""
    a, b = flatten(json.loads(new.read_text())), flatten(json.loads(old.read_text()))
    bad, noted = [], []
    for k in sorted(set(a) | set(b)):
        if close(a.get(k), b.get(k)):
            continue
        (noted if k.split(".")[0] in VOLATILE_JSON else bad).append(k)
    if bad:
        return "DIFFERENT", f"{len(bad)} fields differ, e.g. {bad[:4]}"
    return "MATCH", ("volatile fields differ: " + ", ".join(noted[:6])) if noted else f"{len(a)} fields equal"


def compare_file(new, old):
    """Dispatch on file type. Figures (PNG/PDF) are compared by hash only."""
    if not old.exists():
        return "NOT SHIPPED", "no shipped counterpart"
    if sha(new) == sha(old):
        return "IDENTICAL", "byte-identical"
    suffix = new.suffix.lower()
    if suffix == ".csv":
        return compare_csv(new, old)
    if suffix == ".json":
        return compare_json(new, old)
    if suffix in {".png", ".pdf"}:
        return "FIGURE BYTES DIFFER", "rendered bytes differ (check visually)"
    return "DIFFERENT", "text differs"


def shipped_diff(run, shipped, mine_shipped):
    """Compare every file the run produced with the committed copy."""
    inputs = {line.split("  ", 1)[1].strip()[2:] for line in (run / "input_sha256.txt").read_text().splitlines()}
    rows = []
    pairs = []
    for f in sorted((run / "pkg").rglob("*")):
        rel = f.relative_to(run).as_posix()
        if f.is_file() and f.suffix not in SKIP_SUFFIX | FIGURE_SUFFIX and rel not in inputs and f.name != ".DS_Store":
            pairs.append((f, shipped / f.relative_to(run / "pkg")))
    for f in sorted((run / "basheer" / "derived").rglob("*")):
        if f.is_file() and f.suffix not in FIGURE_SUFFIX:
            pairs.append((f, mine_shipped / f.relative_to(run / "basheer" / "derived")))
    for new, old in pairs:
        status, detail = compare_file(new, old)
        rows.append({"rerun": new.relative_to(run).as_posix(), "shipped": str(old), "status": status, "detail": detail})
    # Committed outputs the run did not produce (no script writes them).
    produced = {Path(r["shipped"]) for r in rows}
    for old in sorted(shipped.rglob("*")):
        if old.is_file() and old.suffix not in SKIP_SUFFIX and old.name not in RECORD_FILES | {".DS_Store"} and "inputs" not in old.parts \
                and old not in produced and not (run / "pkg" / old.relative_to(shipped)).exists():
            rows.append({"rerun": "", "shipped": str(old), "status": "NOT RERUN", "detail": "no script in the run writes this file"})
    return rows


def parse_quoted(text):
    """'−1.15' -> Decimal('-1.15'); '2,040' -> Decimal('2040'); '.035' -> Decimal('0.035')."""
    return Decimal(text.replace("−", "-").replace(",", "").strip())


def round_half_up(x, decimals):
    """Round like a person reads a table (0.5 rounds up), not banker's rounding."""
    q = Decimal(1).scaleb(-int(decimals))
    r = Decimal(repr(float(x))).quantize(q, rounding=ROUND_HALF_UP)
    return r + 0  # turns -0.00 into 0.00


def lookup(run, file, flt, field):
    """Fetch the rerun value a claim refers to."""
    path = run / file
    if path.suffix == ".json":
        value = json.loads(path.read_text())
        for part in field.split("."):
            value = value[int(part)] if isinstance(value, list) else value[part]
        return value
    df = pd.read_csv(path, encoding="utf-8-sig")
    for cond in filter(None, flt.split(";")):
        col, val = cond.split("=", 1)
        df = df[df[col].astype(str) == val]
    kind, _, rest = field.partition(":")
    if kind == "argmax":
        col, label = rest.split("@")
        return str(df.loc[df[col].idxmax(), label])
    if kind in {"min", "max"}:
        return getattr(df[rest], kind)()
    if kind == "allci0":
        lo, hi = rest.split("@")
        return "yes" if ((df[lo] < 0) & (df[hi] > 0)).all() else "no"
    if len(df) != 1:
        raise ValueError(f"filter '{flt}' matched {len(df)} rows")
    return df.iloc[0][field]


def check_claims(run, claims_path):
    """Compare every quoted number with the rerun value at the quoted precision."""
    rows = []
    with open(claims_path, encoding="utf-8") as handle:
        for c in csv.DictReader(handle):
            if not c["id"] or c["id"].startswith("#"):
                continue
            try:
                value = lookup(run, c["file"], c["filter"], c["field"])
                if c["decimals"] == "":
                    shown, ok = str(value), str(value) == c["quoted"]
                else:
                    shown = round_half_up(value, c["decimals"])
                    ok = shown == parse_quoted(c["quoted"])
                rows.append({**c, "rerun_value": value, "rerun_rounded": shown, "result": "PASS" if ok else "FAIL"})
            except Exception as exc:  # a missing file/row is a failure, not a crash
                rows.append({**c, "rerun_value": "", "rerun_rounded": "", "result": f"ERROR {exc}"})
    return rows


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--shipped", type=Path, required=True)
    p.add_argument("--mine-shipped", type=Path, required=True)
    p.add_argument("--claims", type=Path, required=True)
    a = p.parse_args()

    diff = shipped_diff(a.run, a.shipped, a.mine_shipped)
    pd.DataFrame(diff).to_csv(a.run / "compare_shipped.csv", index=False)
    claims = check_claims(a.run, a.claims)
    pd.DataFrame(claims).to_csv(a.run / "claims_check.csv", index=False)

    # Console summary.
    print("\nCommitted-results comparison (compare_shipped.csv):")
    for status in sorted({r["status"] for r in diff}):
        print(f"  {status:22s} {sum(r['status'] == status for r in diff)}")
    for r in diff:
        if r["status"] not in {"IDENTICAL", "MATCH"}:
            print(f"    {r['status']:20s} {r['rerun'] or r['shipped']}: {r['detail']}")
    failed = [c for c in claims if c["result"] != "PASS"]
    print(f"\nDeck/report numbers (claims_check.csv): {len(claims) - len(failed)} of {len(claims)} match")
    for c in failed:
        print(f"    {c['result']}: {c['id']} {c['where']} quoted {c['quoted']}, rerun {c['rerun_rounded']} ({c['rerun_value']})")

    data_diff = [r for r in diff if r["status"] == "DIFFERENT"]
    sys.exit(1 if failed or data_diff else 0)


if __name__ == "__main__":
    main()
