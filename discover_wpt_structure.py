#!/usr/bin/env python3
"""
Discovery script: extracts the actual structure, all field names, all categories,
all subcategories, and data anomalies from out.json so the analysis script can
be written against real data rather than assumptions.

Output: wpt_discovery.txt
"""

import json
from collections import defaultdict, Counter

INPUT_FILE = "out.json"
OUTPUT_FILE = "wpt_discovery.txt"


def main():
    print(f"Loading {INPUT_FILE}...")
    with open(INPUT_FILE, "r") as f:
        data = json.load(f)
    print(f"Loaded {len(data)} entries. Discovering structure...")

    lines = []

    # ---- 1. TOP-LEVEL STRUCTURE ----
    lines.append("=" * 80)
    lines.append("1. TOP-LEVEL ENTRY STRUCTURE")
    lines.append("=" * 80)
    lines.append("")

    # Collect all unique keys across all entries
    all_keys = Counter()
    key_types = defaultdict(Counter)  # key -> {type: count}
    entries_with_null_cases = 0
    entries_with_missing_cases = 0
    entries_with_empty_cases = 0
    total_entries = len(data)

    for entry in data:
        for k, v in entry.items():
            all_keys[k] += 1
            key_types[k][type(v).__name__] += 1
        if "cases" not in entry:
            entries_with_missing_cases += 1
        elif entry["cases"] is None:
            entries_with_null_cases += 1
        elif len(entry["cases"]) == 0:
            entries_with_empty_cases += 1

    lines.append("  Fields found across all entries:")
    lines.append(f"  {'Field':<20} {'Present In':>10} / {total_entries}  Types")
    lines.append(f"  {'-'*20} {'-'*10}   {'-'*5}  {'-'*30}")
    for key, count in sorted(all_keys.items(), key=lambda x: -x[1]):
        types_str = ", ".join(f"{t}({c})" for t, c in key_types[key].most_common())
        lines.append(f"  {key:<20} {count:>10} / {total_entries}  {types_str}")

    lines.append("")
    lines.append(f"  Entries with 'cases' missing entirely: {entries_with_missing_cases}")
    lines.append(f"  Entries with 'cases' = null:           {entries_with_null_cases}")
    lines.append(f"  Entries with 'cases' = []:             {entries_with_empty_cases}")

    # ---- 2. CASE-LEVEL STRUCTURE ----
    lines.append("")
    lines.append("=" * 80)
    lines.append("2. CASE-LEVEL STRUCTURE (inside 'cases' arrays)")
    lines.append("=" * 80)
    lines.append("")

    case_keys = Counter()
    case_key_types = defaultdict(Counter)
    cases_sampled = 0

    for entry in data:
        cases = entry.get("cases")
        if not cases:
            continue
        for case in cases:
            cases_sampled += 1
            for k, v in case.items():
                case_keys[k] += 1
                case_key_types[k][type(v).__name__] += 1

    lines.append(f"  Total cases examined: {cases_sampled:,}")
    lines.append("")
    lines.append(f"  {'Field':<20} {'Present In':>12} / {cases_sampled:,}  Types")
    lines.append(f"  {'-'*20} {'-'*12}   {'-'*10}  {'-'*30}")
    for key, count in sorted(case_keys.items(), key=lambda x: -x[1]):
        types_str = ", ".join(f"{t}({c})" for t, c in case_key_types[key].most_common())
        lines.append(f"  {key:<20} {count:>12} / {cases_sampled:,}  {types_str}")

    # ---- 3. SAMPLE ENTRIES ----
    lines.append("")
    lines.append("=" * 80)
    lines.append("3. SAMPLE ENTRIES (first 3 passing, first 3 failing, first 3 with null cases)")
    lines.append("=" * 80)
    lines.append("")

    passing_samples = []
    failing_samples = []
    null_case_samples = []

    for entry in data:
        if entry.get("pass") and len(passing_samples) < 3:
            passing_samples.append(entry)
        if not entry.get("pass") and entry.get("cases") and len(failing_samples) < 3:
            failing_samples.append(entry)
        if entry.get("cases") is None and len(null_case_samples) < 3:
            null_case_samples.append(entry)

    for label, samples in [("PASSING", passing_samples), ("FAILING", failing_samples), ("NULL CASES", null_case_samples)]:
        lines.append(f"  --- {label} ---")
        for s in samples:
            # Truncate cases for readability
            display = dict(s)
            if display.get("cases") and len(display["cases"]) > 3:
                display["cases"] = display["cases"][:3] + [f"... ({len(s['cases'])} total)"]
            lines.append(f"  {json.dumps(display, indent=4, default=str)}")
        lines.append("")

    # ---- 4. ALL TOP-LEVEL CATEGORIES ----
    lines.append("=" * 80)
    lines.append("4. ALL TOP-LEVEL CATEGORIES (from test name paths)")
    lines.append("=" * 80)
    lines.append("")

    categories = defaultdict(lambda: {"suites": 0, "cases": 0, "passing_cases": 0})
    for entry in data:
        parts = entry["name"].strip("/").split("/")
        cat = parts[0] if parts else "unknown"
        cases = entry.get("cases") or []
        categories[cat]["suites"] += 1
        categories[cat]["cases"] += len(cases)
        categories[cat]["passing_cases"] += sum(1 for c in cases if c.get("pass", False))

    lines.append(f"  Total unique categories: {len(categories)}")
    lines.append("")
    lines.append(f"  {'Category':<45} {'Suites':>7} {'Cases':>9} {'Pass':>9} {'Pass%':>6}")
    lines.append(f"  {'-'*45} {'-'*7} {'-'*9} {'-'*9} {'-'*6}")
    for cat, s in sorted(categories.items(), key=lambda x: x[1]["cases"], reverse=True):
        pct = (s["passing_cases"] / s["cases"] * 100) if s["cases"] else 0
        lines.append(f"  {cat:<45} {s['suites']:>7,} {s['cases']:>9,} {s['passing_cases']:>9,} {pct:>5.1f}%")

    # ---- 5. ALL SUBCATEGORIES (2-level) ----
    lines.append("")
    lines.append("=" * 80)
    lines.append("5. ALL SUBCATEGORIES (2-level, 50+ cases)")
    lines.append("=" * 80)
    lines.append("")

    subcategories = defaultdict(lambda: {"suites": 0, "cases": 0, "passing_cases": 0})
    for entry in data:
        parts = entry["name"].strip("/").split("/")
        if len(parts) >= 2:
            subcat = f"{parts[0]}/{parts[1]}"
        else:
            subcat = parts[0] if parts else "unknown"
        cases = entry.get("cases") or []
        subcategories[subcat]["suites"] += 1
        subcategories[subcat]["cases"] += len(cases)
        subcategories[subcat]["passing_cases"] += sum(1 for c in cases if c.get("pass", False))

    lines.append(f"  Total unique subcategories: {len(subcategories)}")
    lines.append("")
    lines.append(f"  {'Subcategory':<55} {'Suites':>7} {'Cases':>9} {'Pass':>9} {'Pass%':>6}")
    lines.append(f"  {'-'*55} {'-'*7} {'-'*9} {'-'*9} {'-'*6}")
    for subcat, s in sorted(subcategories.items(), key=lambda x: x[1]["cases"], reverse=True):
        if s["cases"] < 50:
            continue
        pct = (s["passing_cases"] / s["cases"] * 100) if s["cases"] else 0
        lines.append(f"  {subcat:<55} {s['suites']:>7,} {s['cases']:>9,} {s['passing_cases']:>9,} {pct:>5.1f}%")

    # ---- 6. ALL CSS SUBCATEGORIES ----
    lines.append("")
    lines.append("=" * 80)
    lines.append("6. ALL CSS SUBCATEGORIES")
    lines.append("=" * 80)
    lines.append("")

    css_subcats = {k: v for k, v in subcategories.items() if k.startswith("css/")}
    lines.append(f"  Total CSS subcategories: {len(css_subcats)}")
    lines.append("")
    lines.append(f"  {'CSS Subcat':<55} {'Cases':>9} {'Pass':>9} {'Pass%':>6}")
    lines.append(f"  {'-'*55} {'-'*9} {'-'*9} {'-'*6}")
    for subcat, s in sorted(css_subcats.items(), key=lambda x: x[1]["cases"], reverse=True):
        pct = (s["passing_cases"] / s["cases"] * 100) if s["cases"] else 0
        lines.append(f"  {subcat:<55} {s['cases']:>9,} {s['passing_cases']:>9,} {pct:>5.1f}%")

    # ---- 7. VALUE DISTRIBUTIONS ----
    lines.append("")
    lines.append("=" * 80)
    lines.append("7. VALUE DISTRIBUTIONS")
    lines.append("=" * 80)
    lines.append("")

    # pass field values
    pass_values = Counter()
    crash_values = Counter()
    for entry in data:
        pass_values[entry.get("pass")] += 1
        crash_values[entry.get("crash")] += 1

    lines.append("  'pass' field values:")
    for val, count in pass_values.most_common():
        lines.append(f"    {val!r:<15} {count:>8,}")

    lines.append("")
    lines.append("  'crash' field values:")
    for val, count in crash_values.most_common():
        lines.append(f"    {val!r:<15} {count:>8,}")

    # elapsed distribution
    lines.append("")
    lines.append("  'elapsed' field (nanoseconds) distribution:")
    elapsed_vals = [e.get("elapsed", 0) for e in data]
    elapsed_vals.sort()
    lines.append(f"    min:    {elapsed_vals[0]:>15,}")
    lines.append(f"    p25:    {elapsed_vals[len(elapsed_vals)//4]:>15,}")
    lines.append(f"    median: {elapsed_vals[len(elapsed_vals)//2]:>15,}")
    lines.append(f"    p75:    {elapsed_vals[3*len(elapsed_vals)//4]:>15,}")
    lines.append(f"    p95:    {elapsed_vals[int(len(elapsed_vals)*0.95)]:>15,}")
    lines.append(f"    p99:    {elapsed_vals[int(len(elapsed_vals)*0.99)]:>15,}")
    lines.append(f"    max:    {elapsed_vals[-1]:>15,}")
    lines.append(f"    >= 5s:  {sum(1 for e in elapsed_vals if e >= 5_000_000_000):>15,}")

    # ---- 8. ANOMALIES ----
    lines.append("")
    lines.append("=" * 80)
    lines.append("8. ANOMALIES & EDGE CASES")
    lines.append("=" * 80)
    lines.append("")

    # Entries where pass=true but some cases fail
    pass_true_with_failures = 0
    pass_false_all_cases_pass = 0
    for entry in data:
        cases = entry.get("cases") or []
        if not cases:
            continue
        case_fails = sum(1 for c in cases if not c.get("pass", False))
        if entry.get("pass") and case_fails > 0:
            pass_true_with_failures += 1
        if not entry.get("pass") and case_fails == 0 and len(cases) > 0:
            pass_false_all_cases_pass += 1

    lines.append(f"  Suites marked pass=true but have failing cases: {pass_true_with_failures}")
    lines.append(f"  Suites marked pass=false but all cases pass:    {pass_false_all_cases_pass}")

    # Entries with unexpected fields
    expected_keys = {"pass", "crash", "name", "cases", "elapsed"}
    unexpected = Counter()
    for entry in data:
        for k in entry:
            if k not in expected_keys:
                unexpected[k] += 1
    if unexpected:
        lines.append("")
        lines.append("  Unexpected fields found:")
        for k, count in unexpected.most_common():
            lines.append(f"    '{k}' in {count} entries")
    else:
        lines.append("  No unexpected fields found at entry level.")

    # Case-level unexpected fields
    expected_case_keys = {"pass", "name", "message"}
    unexpected_case = Counter()
    for entry in data:
        for case in (entry.get("cases") or []):
            for k in case:
                if k not in expected_case_keys:
                    unexpected_case[k] += 1
    if unexpected_case:
        lines.append("")
        lines.append("  Unexpected case-level fields found:")
        for k, count in unexpected_case.most_common():
            lines.append(f"    '{k}' in {count} cases")
    else:
        lines.append("  No unexpected fields found at case level.")

    # Cases with pass=true but a message
    pass_with_msg = 0
    fail_no_msg = 0
    for entry in data:
        for case in (entry.get("cases") or []):
            if case.get("pass") and case.get("message"):
                pass_with_msg += 1
            if not case.get("pass") and not case.get("message"):
                fail_no_msg += 1
    lines.append(f"\n  Passing cases that have a message field: {pass_with_msg:,}")
    lines.append(f"  Failing cases with no message:           {fail_no_msg:,}")

    # ---- 9. PATH DEPTH ANALYSIS ----
    lines.append("")
    lines.append("=" * 80)
    lines.append("9. PATH DEPTH ANALYSIS")
    lines.append("=" * 80)
    lines.append("")

    depth_counts = Counter()
    for entry in data:
        parts = entry["name"].strip("/").split("/")
        depth_counts[len(parts)] += 1

    lines.append("  Path depth distribution (number of / segments):")
    for depth, count in sorted(depth_counts.items()):
        lines.append(f"    depth {depth}: {count:>7,} suites")

    report = "\n".join(lines)
    with open(OUTPUT_FILE, "w") as f:
        f.write(report)

    print(f"\nDiscovery report written to {OUTPUT_FILE}")
    print(f"Found {len(categories)} categories, {len(subcategories)} subcategories")


if __name__ == "__main__":
    main()
