#!/usr/bin/env python3
"""
Analyze Lightpanda's Web Platform Test results from out.json.

Structure (verified via discovery):
  Entry: {pass: bool, crash: bool, name: str, cases: list|null, elapsed: int, message?: str}
  Case:  {pass: bool, name: str, message?: str}

- 791 entries have cases=null with a suite-level 'message' (infrastructure failures)
- 27,173 failing cases have no message field
- 260 unique top-level categories, 80 CSS subcategories
- 'elapsed' is in nanoseconds; >= 5s indicates timeout (25% of suites)

Usage: python3 analyze_wpt.py
Output: wpt_analysis.txt
"""

import json
import math
import re
from collections import defaultdict

INPUT_FILE = "out.json"
OUTPUT_FILE = "wpt_analysis.txt"

TIMEOUT_NS = 5_000_000_000

# Modern web app requirements with importance weights (1-5).
# Keys are exact category names as they appear in the data (case-sensitive).
# Verified against the 260 categories found in discovery.
MODERN_WEB_APP_REQUIREMENTS = {
    # Core Platform (weight 5 = absolutely essential)
    "dom":           {"weight": 5, "label": "DOM APIs",         "group": "Core Platform"},
    "html":          {"weight": 5, "label": "HTML Spec",        "group": "Core Platform"},
    "css":           {"weight": 5, "label": "CSS",              "group": "Core Platform"},
    "ecmascript":    {"weight": 5, "label": "ECMAScript",       "group": "Core Platform"},
    "url":           {"weight": 4, "label": "URL Parsing",      "group": "Core Platform"},
    "encoding":      {"weight": 3, "label": "Text Encoding",    "group": "Core Platform"},
    "webidl":        {"weight": 3, "label": "WebIDL",           "group": "Core Platform"},
    "quirks":        {"weight": 2, "label": "Quirks Mode",      "group": "Core Platform"},
    "domparsing":    {"weight": 3, "label": "DOM Parsing",      "group": "Core Platform"},
    "domxpath":      {"weight": 1, "label": "DOM XPath",        "group": "Core Platform"},
    "js":            {"weight": 3, "label": "JS Builtins",      "group": "Core Platform"},

    # Networking
    "fetch":         {"weight": 5, "label": "Fetch API",        "group": "Networking"},
    "cors":          {"weight": 5, "label": "CORS",             "group": "Networking"},
    "xhr":           {"weight": 4, "label": "XMLHttpRequest",   "group": "Networking"},
    "websockets":    {"weight": 4, "label": "WebSockets",       "group": "Networking"},
    "eventsource":   {"weight": 3, "label": "EventSource/SSE",  "group": "Networking"},
    "beacon":        {"weight": 2, "label": "Beacon API",       "group": "Networking"},
    "webtransport":  {"weight": 2, "label": "WebTransport",     "group": "Networking"},

    # Storage & Data
    "webstorage":    {"weight": 5, "label": "Web Storage",      "group": "Storage & Data"},
    "cookies":       {"weight": 5, "label": "Cookies",          "group": "Storage & Data"},
    "IndexedDB":     {"weight": 4, "label": "IndexedDB",        "group": "Storage & Data"},
    "cookiestore":   {"weight": 2, "label": "Cookie Store API", "group": "Storage & Data"},
    "fs":            {"weight": 2, "label": "File System API",  "group": "Storage & Data"},
    "storage":       {"weight": 3, "label": "Storage API",      "group": "Storage & Data"},

    # Workers & Threading
    "workers":       {"weight": 5, "label": "Web Workers",      "group": "Workers & Threading"},
    "service-workers": {"weight": 4, "label": "Service Workers", "group": "Workers & Threading"},
    "worklets":      {"weight": 2, "label": "Worklets",         "group": "Workers & Threading"},

    # Rendering & Graphics
    "webgl":         {"weight": 3, "label": "WebGL",            "group": "Rendering & Graphics"},
    "web-animations": {"weight": 4, "label": "Web Animations",  "group": "Rendering & Graphics"},
    "svg":           {"weight": 3, "label": "SVG",              "group": "Rendering & Graphics"},
    "fullscreen":    {"weight": 3, "label": "Fullscreen API",   "group": "Rendering & Graphics"},
    "mathml":        {"weight": 1, "label": "MathML",           "group": "Rendering & Graphics"},

    # Web Components
    "custom-elements": {"weight": 4, "label": "Custom Elements", "group": "Web Components"},
    "shadow-dom":    {"weight": 4, "label": "Shadow DOM",       "group": "Web Components"},

    # Security & Policy
    "content-security-policy": {"weight": 5, "label": "CSP",               "group": "Security & Policy"},
    "referrer-policy":         {"weight": 4, "label": "Referrer Policy",    "group": "Security & Policy"},
    "mixed-content":           {"weight": 4, "label": "Mixed Content",      "group": "Security & Policy"},
    "permissions-policy":      {"weight": 3, "label": "Permissions Policy", "group": "Security & Policy"},
    "trusted-types":           {"weight": 3, "label": "Trusted Types",      "group": "Security & Policy"},
    "upgrade-insecure-requests": {"weight": 3, "label": "Upgrade Insecure", "group": "Security & Policy"},
    "subresource-integrity":   {"weight": 3, "label": "SRI",               "group": "Security & Policy"},
    "x-frame-options":         {"weight": 3, "label": "X-Frame-Options",   "group": "Security & Policy"},
    "secure-contexts":         {"weight": 2, "label": "Secure Contexts",   "group": "Security & Policy"},

    # Streams & Files
    "streams":       {"weight": 4, "label": "Streams API",     "group": "Streams & Files"},
    "compression":   {"weight": 2, "label": "Compression API", "group": "Streams & Files"},
    "FileAPI":       {"weight": 4, "label": "File API",        "group": "Streams & Files"},

    # Performance & Observability
    "performance-timeline":    {"weight": 3, "label": "Perf Timeline",      "group": "Performance APIs"},
    "navigation-timing":       {"weight": 3, "label": "Navigation Timing",  "group": "Performance APIs"},
    "resource-timing":         {"weight": 3, "label": "Resource Timing",    "group": "Performance APIs"},
    "user-timing":             {"weight": 2, "label": "User Timing",        "group": "Performance APIs"},
    "paint-timing":            {"weight": 2, "label": "Paint Timing",       "group": "Performance APIs"},
    "largest-contentful-paint": {"weight": 2, "label": "LCP",               "group": "Performance APIs"},
    "event-timing":            {"weight": 2, "label": "Event Timing",       "group": "Performance APIs"},
    "layout-instability":      {"weight": 2, "label": "Layout Instability", "group": "Performance APIs"},
    "long-animation-frame":    {"weight": 1, "label": "Long Anim Frame",   "group": "Performance APIs"},
    "hr-time":                 {"weight": 2, "label": "High-Res Time",     "group": "Performance APIs"},

    # DOM Observation
    "resize-observer":       {"weight": 4, "label": "Resize Observer",       "group": "DOM Observation"},
    "intersection-observer": {"weight": 4, "label": "Intersection Observer", "group": "DOM Observation"},

    # User Input & Events
    "pointerevents": {"weight": 4, "label": "Pointer Events",  "group": "User Input"},
    "uievents":      {"weight": 4, "label": "UI Events",       "group": "User Input"},
    "touch-events":  {"weight": 3, "label": "Touch Events",    "group": "User Input"},
    "input-events":  {"weight": 3, "label": "Input Events",    "group": "User Input"},
    "selection":     {"weight": 3, "label": "Selection API",    "group": "User Input"},
    "clipboard-apis": {"weight": 3, "label": "Clipboard APIs", "group": "User Input"},
    "focus":         {"weight": 2, "label": "Focus API",        "group": "User Input"},

    # Navigation & Messaging
    "navigation-api":  {"weight": 3, "label": "Navigation API",  "group": "Navigation & Messaging"},
    "webmessaging":    {"weight": 4, "label": "Web Messaging",   "group": "Navigation & Messaging"},

    # Media
    "webaudio":          {"weight": 2, "label": "Web Audio",     "group": "Media"},
    "webrtc":            {"weight": 3, "label": "WebRTC",        "group": "Media"},
    "media-source":      {"weight": 2, "label": "Media Source",  "group": "Media"},
    "webcodecs":         {"weight": 2, "label": "WebCodecs",     "group": "Media"},
    "webvtt":            {"weight": 1, "label": "WebVTT",        "group": "Media"},

    # Crypto
    "WebCryptoAPI":      {"weight": 3, "label": "Web Crypto",    "group": "Crypto"},

    # Modern APIs
    "wasm":              {"weight": 4, "label": "WebAssembly",    "group": "Modern APIs"},
    "web-locks":         {"weight": 3, "label": "Web Locks",      "group": "Modern APIs"},
    "import-maps":       {"weight": 3, "label": "Import Maps",    "group": "Modern APIs"},
    "permissions":       {"weight": 3, "label": "Permissions API", "group": "Modern APIs"},
    "notifications":     {"weight": 2, "label": "Notifications",  "group": "Modern APIs"},
    "mimesniff":         {"weight": 2, "label": "MIME Sniffing",   "group": "Modern APIs"},
    "requestidlecallback": {"weight": 2, "label": "requestIdleCallback", "group": "Modern APIs"},
    "page-visibility":   {"weight": 2, "label": "Page Visibility", "group": "Modern APIs"},
    "inert":             {"weight": 2, "label": "Inert Attribute", "group": "Modern APIs"},
    "close-watcher":     {"weight": 2, "label": "Close Watcher",  "group": "Modern APIs"},
    "scheduler":         {"weight": 2, "label": "Scheduler API",  "group": "Modern APIs"},

    # Content & Editing
    "editing":           {"weight": 3, "label": "Editing APIs",    "group": "Content & Editing"},
    "sanitizer-api":     {"weight": 2, "label": "Sanitizer API",   "group": "Content & Editing"},

    # Scrolling & Animation
    "scroll-animations": {"weight": 2, "label": "Scroll Animations", "group": "Scrolling & Layout"},
    "scroll-to-text-fragment": {"weight": 1, "label": "Scroll-to-Text", "group": "Scrolling & Layout"},
}


def extract_category(name):
    parts = name.strip("/").split("/")
    return parts[0] if parts else "unknown"


def extract_subcategory(name):
    parts = name.strip("/").split("/")
    if len(parts) >= 2:
        return f"{parts[0]}/{parts[1]}"
    return parts[0] if parts else "unknown"


def classify_failure(msg):
    """Classify a failure message into a failure type."""
    if not msg:
        return "no_message"

    text = msg.split("|")[-1].strip() if "|" in msg else msg.strip()

    if re.search(r'\bis not defined\b', text):
        return "not_defined"
    if re.search(r'\bis not a function\b', text):
        return "not_a_function"
    if re.search(r'\bis not a constructor\b', text):
        return "not_a_constructor"
    if 'does not have own property' in text:
        return "missing_property"
    if 'The test never reaches the completion callback' in text:
        return "timeout_no_completion"
    if 'Test timed out' in text:
        return "timeout_explicit"
    if re.search(r'assert_equals:.*expected.*but got', text):
        return "wrong_value"
    if re.search(r'assert_true:.*expected true got false', text):
        return "assert_true_failed"
    if re.search(r'assert_false:.*expected false got true', text):
        return "assert_false_failed"
    if 'assert_throws' in text:
        return "wrong_exception"
    if 'assert_unreached' in text:
        return "unexpected_path"
    if 'Unhandled rejection' in text:
        return "unhandled_rejection"
    if 'promise_test' in text:
        return "promise_failure"

    return "other"


FAILURE_TYPE_LABELS = {
    "not_defined":          "API/Object Not Defined (not implemented)",
    "not_a_function":       "Method Not A Function (not implemented)",
    "not_a_constructor":    "Constructor Missing (not implemented)",
    "missing_property":     "Missing Property (not implemented)",
    "timeout_no_completion": "Test Never Completed (hang/timeout)",
    "timeout_explicit":     "Explicit Test Timeout",
    "wrong_value":          "Wrong Value Returned (buggy impl)",
    "assert_true_failed":   "Assert True Failed (buggy impl)",
    "assert_false_failed":  "Assert False Failed (buggy impl)",
    "wrong_exception":      "Wrong Exception Type (buggy impl)",
    "unexpected_path":      "Reached Unexpected Code Path (buggy impl)",
    "unhandled_rejection":  "Unhandled Promise Rejection",
    "promise_failure":      "Promise Test Failure",
    "no_message":           "No Error Message Provided",
    "other":                "Other",
}

NOT_IMPL_TYPES = ["not_defined", "not_a_function", "not_a_constructor", "missing_property"]
BUGGY_TYPES = ["wrong_value", "assert_true_failed", "assert_false_failed", "wrong_exception", "unexpected_path"]
TIMEOUT_TYPES = ["timeout_no_completion", "timeout_explicit"]
OTHER_TYPES = ["unhandled_rejection", "promise_failure", "no_message", "other"]


def extract_missing_api(msg):
    """Extract the specific API/object name that is not defined/not a function."""
    if not msg:
        return None
    text = msg.split("|")[-1].strip() if "|" in msg else msg.strip()

    m = re.search(r'(\w[\w.]*)\s+is not defined', text)
    if m:
        return m.group(1)

    m = re.search(r'([\w.]+)\s+is not a function', text)
    if m:
        return m.group(1)

    m = re.search(r'([\w.]+)\s+is not a constructor', text)
    if m:
        return m.group(1)

    m = re.search(r'does not have own property "(\w+)"', text)
    if m:
        return m.group(1)

    return None


def main():
    print(f"Loading {INPUT_FILE}... (this may take a moment for large files)")
    with open(INPUT_FILE, "r") as f:
        data = json.load(f)

    print(f"Loaded {len(data)} test suites. Analyzing...")

    # ================================================================
    # DATA COLLECTION PASS
    # ================================================================

    total_suites = len(data)
    passing_suites = 0
    failing_suites = 0
    crashing_suites = 0
    timeout_suites = 0
    null_case_suites = 0

    total_cases = 0
    passing_cases = 0
    failing_cases = 0

    # Excluding encoding
    total_cases_no_enc = 0
    passing_cases_no_enc = 0

    # Per-category stats
    cat_stats = defaultdict(lambda: {
        "total_cases": 0, "passing_cases": 0, "failing_cases": 0,
        "total_suites": 0, "passing_suites": 0, "crashing_suites": 0,
        "timeout_suites": 0, "null_case_suites": 0,
        "fully_passing_suites": 0,
        "partially_passing_suites": 0,
        "zero_passing_suites": 0,
    })

    # Per-subcategory stats
    subcat_stats = defaultdict(lambda: {
        "total_cases": 0, "passing_cases": 0,
        "total_suites": 0, "passing_suites": 0,
    })

    # Failure classification
    failure_type_counts = defaultdict(int)
    failure_type_by_cat = defaultdict(lambda: defaultdict(int))

    # Missing API inventory
    missing_apis = defaultdict(int)
    missing_api_categories = defaultdict(lambda: defaultdict(int))

    # Raw failure reasons
    failure_reasons = defaultdict(int)

    # Suite-level message tracking (for null-case suites)
    suite_level_messages = defaultdict(int)

    # Crash & timeout details
    crash_details = []
    timeout_details = []

    for suite in data:
        cat = extract_category(suite["name"])
        subcat = extract_subcategory(suite["name"])
        cases = suite.get("cases")
        is_null_cases = cases is None
        cases = cases or []
        is_crash = suite.get("crash", False)
        is_timeout = suite.get("elapsed", 0) >= TIMEOUT_NS
        suite_passed = suite.get("pass", False)

        suite_pass_count = sum(1 for c in cases if c.get("pass", False))
        suite_fail_count = len(cases) - suite_pass_count

        # Suite-level
        if suite_passed:
            passing_suites += 1
        else:
            failing_suites += 1
        if is_crash:
            crashing_suites += 1
            crash_details.append(suite["name"])
        if is_timeout:
            timeout_suites += 1
            if len(timeout_details) < 200:
                timeout_details.append(suite["name"])
        if is_null_cases:
            null_case_suites += 1
            suite_msg = suite.get("message", "")
            if suite_msg:
                # Truncate for grouping
                key = suite_msg[:100]
                suite_level_messages[key] += 1

        # Case-level
        total_cases += len(cases)
        passing_cases += suite_pass_count
        failing_cases += suite_fail_count

        if cat.lower() != "encoding":
            total_cases_no_enc += len(cases)
            passing_cases_no_enc += suite_pass_count

        # Category stats
        cs = cat_stats[cat]
        cs["total_suites"] += 1
        cs["passing_suites"] += 1 if suite_passed else 0
        cs["crashing_suites"] += 1 if is_crash else 0
        cs["timeout_suites"] += 1 if is_timeout else 0
        cs["null_case_suites"] += 1 if is_null_cases else 0
        cs["total_cases"] += len(cases)
        cs["passing_cases"] += suite_pass_count
        cs["failing_cases"] += suite_fail_count

        # Implementation maturity
        if len(cases) > 0:
            if suite_pass_count == len(cases):
                cs["fully_passing_suites"] += 1
            elif suite_pass_count > 0:
                cs["partially_passing_suites"] += 1
            else:
                cs["zero_passing_suites"] += 1
        elif not suite_passed:
            cs["zero_passing_suites"] += 1

        # Subcategory
        ss = subcat_stats[subcat]
        ss["total_suites"] += 1
        ss["passing_suites"] += 1 if suite_passed else 0
        ss["total_cases"] += len(cases)
        ss["passing_cases"] += suite_pass_count

        # Failure analysis (case-level)
        for c in cases:
            if not c.get("pass", False):
                msg = c.get("message", "")
                ftype = classify_failure(msg)
                failure_type_counts[ftype] += 1
                failure_type_by_cat[cat][ftype] += 1

                api = extract_missing_api(msg)
                if api:
                    missing_apis[api] += 1
                    missing_api_categories[api][cat] += 1

                if msg:
                    reason = msg.split("|")[-1].strip() if "|" in msg else msg.strip()
                    if len(reason) > 120:
                        reason = reason[:120] + "..."
                    failure_reasons[reason] += 1

    # ================================================================
    # REPORT GENERATION
    # ================================================================

    lines = []

    def section(title):
        lines.append("")
        lines.append("=" * 100)
        lines.append(f"## {title}")
        lines.append("=" * 100)
        lines.append("")

    lines.append("=" * 100)
    lines.append("LIGHTPANDA WEB PLATFORM TEST (WPT) — COMPREHENSIVE ANALYSIS REPORT")
    lines.append(f"Data source: {INPUT_FILE}")
    lines.append("=" * 100)

    # ---- 1. EXECUTIVE SUMMARY ----
    section("1. EXECUTIVE SUMMARY")

    suite_pass_pct = (passing_suites / total_suites * 100) if total_suites else 0
    case_pass_pct = (passing_cases / total_cases * 100) if total_cases else 0
    case_pass_pct_no_enc = (passing_cases_no_enc / total_cases_no_enc * 100) if total_cases_no_enc else 0

    lines.append(f"  Total test suites:       {total_suites:>10,}")
    lines.append(f"  Passing suites:          {passing_suites:>10,}  ({suite_pass_pct:.1f}%)")
    lines.append(f"  Failing suites:          {failing_suites:>10,}  ({100 - suite_pass_pct:.1f}%)")
    lines.append(f"  Crashing suites:         {crashing_suites:>10,}  ({crashing_suites / total_suites * 100:.2f}%)")
    lines.append(f"  Timed-out suites (>=5s): {timeout_suites:>10,}  ({timeout_suites / total_suites * 100:.1f}%)")
    lines.append(f"  Null-cases suites:       {null_case_suites:>10,}  ({null_case_suites / total_suites * 100:.1f}%)")
    lines.append("")
    lines.append(f"  Total test cases:        {total_cases:>10,}")
    lines.append(f"  Passing cases:           {passing_cases:>10,}  ({case_pass_pct:.1f}%)")
    lines.append(f"  Failing cases:           {failing_cases:>10,}  ({100 - case_pass_pct:.1f}%)")
    lines.append("")
    lines.append("  --- Adjusted (excluding 'encoding' category) ---")
    lines.append(f"  Total cases (no enc):    {total_cases_no_enc:>10,}")
    lines.append(f"  Passing (no enc):        {passing_cases_no_enc:>10,}  ({case_pass_pct_no_enc:.1f}%)")
    lines.append(f"  Failing (no enc):        {total_cases_no_enc - passing_cases_no_enc:>10,}  ({100 - case_pass_pct_no_enc:.1f}%)")
    lines.append("")
    lines.append("  NOTE: 'encoding' contains ~1.14M cases (65% of all) focused on legacy multi-byte")
    lines.append("  character encodings. The adjusted rate is more representative of general compat.")

    # ---- 1b. INFRASTRUCTURE FAILURES (null-case suites) ----
    section("1b. INFRASTRUCTURE FAILURES — Suites With No Test Cases (cases=null)")
    lines.append(f"  {null_case_suites} suites failed before any test cases could run.")
    lines.append("  These have a suite-level 'message' field indicating the infrastructure error.")
    lines.append("")
    lines.append(f"  {'Suite-level error message':<80} {'Count':>6}")
    lines.append(f"  {'-'*80} {'-'*6}")
    for msg, count in sorted(suite_level_messages.items(), key=lambda x: -x[1]):
        lines.append(f"  {msg:<80} {count:>6}")

    # ---- 2. FAILURE CLASSIFICATION ----
    section("2. FAILURE CLASSIFICATION — Not Implemented vs Buggy vs Timeout")

    not_impl_total = sum(failure_type_counts[t] for t in NOT_IMPL_TYPES)
    buggy_total = sum(failure_type_counts[t] for t in BUGGY_TYPES)
    timeout_total = sum(failure_type_counts[t] for t in TIMEOUT_TYPES)
    other_total = sum(failure_type_counts[t] for t in OTHER_TYPES)
    all_failures = not_impl_total + buggy_total + timeout_total + other_total

    def pct_of(n, d):
        return (n / d * 100) if d else 0

    lines.append("  High-level failure breakdown:")
    lines.append("")
    lines.append(f"    NOT IMPLEMENTED (API/feature missing):    {not_impl_total:>10,}  ({pct_of(not_impl_total, all_failures):.1f}%)")
    lines.append(f"    BUGGY (exists but wrong behavior):        {buggy_total:>10,}  ({pct_of(buggy_total, all_failures):.1f}%)")
    lines.append(f"    TIMEOUT (test hung or timed out):         {timeout_total:>10,}  ({pct_of(timeout_total, all_failures):.1f}%)")
    lines.append(f"    OTHER (promise errors, no message, etc):  {other_total:>10,}  ({pct_of(other_total, all_failures):.1f}%)")
    lines.append("")
    lines.append("  Detailed breakdown:")
    lines.append("")
    for ftype in NOT_IMPL_TYPES + BUGGY_TYPES + TIMEOUT_TYPES + OTHER_TYPES:
        count = failure_type_counts[ftype]
        label = FAILURE_TYPE_LABELS[ftype]
        lines.append(f"    {count:>10,}  ({pct_of(count, all_failures):>5.1f}%)  {label}")

    # ---- 3. MISSING API INVENTORY ----
    section("3. MISSING API INVENTORY — APIs/Objects That Don't Exist Yet")
    lines.append("  Extracted from 'X is not defined', 'X is not a function', 'X is not a constructor',")
    lines.append("  and 'does not have own property X' error messages.")
    lines.append("")
    lines.append(f"  {'API/Object':<45} {'Failures':>9}  Affected Categories")
    lines.append(f"  {'-'*45} {'-'*9}  {'-'*40}")

    sorted_apis = sorted(missing_apis.items(), key=lambda x: x[1], reverse=True)
    for api, count in sorted_apis[:100]:
        cats = missing_api_categories[api]
        top_cats = sorted(cats.items(), key=lambda x: x[1], reverse=True)[:3]
        cat_str = ", ".join(f"{c}" for c, _ in top_cats)
        lines.append(f"  {api:<45} {count:>9,}  {cat_str}")

    lines.append("")
    lines.append(f"  Total distinct missing APIs/objects: {len(missing_apis)}")

    # ---- 4. IMPLEMENTATION MATURITY ----
    section("4. IMPLEMENTATION MATURITY BY CATEGORY")
    lines.append("  Suites classified as:")
    lines.append("    FULL = all cases pass | PART = some pass | ZERO = none pass | T/O = timed out | NULL = no cases")
    lines.append("")
    lines.append(f"  {'Category':<30} {'Suites':>6} {'FULL':>6} {'PART':>6} {'ZERO':>6} {'T/O':>6} {'NULL':>5}  {'Cases':>9} {'Pass%':>6}")
    lines.append(f"  {'-'*30} {'-'*6} {'-'*6} {'-'*6} {'-'*6} {'-'*6} {'-'*5}  {'-'*9} {'-'*6}")

    sorted_cats = sorted(cat_stats.items(), key=lambda x: x[1]["failing_cases"], reverse=True)
    for cat, s in sorted_cats:
        pct = pct_of(s["passing_cases"], s["total_cases"])
        lines.append(
            f"  {cat:<30} {s['total_suites']:>6,} {s['fully_passing_suites']:>6,} "
            f"{s['partially_passing_suites']:>6,} {s['zero_passing_suites']:>6,} "
            f"{s['timeout_suites']:>6,} {s['null_case_suites']:>5,}  "
            f"{s['total_cases']:>9,} {pct:>5.1f}%"
        )

    # ---- 5. MODERN WEB APP READINESS SCORECARD ----
    section("5. MODERN WEB APP READINESS SCORECARD")
    lines.append("  Weighted assessment of APIs needed for a modern web application.")
    lines.append("  Weight: 5=essential, 4=important, 3=expected, 2=common, 1=nice-to-have")
    lines.append("")

    current_group = None
    total_weighted_score = 0
    total_weighted_possible = 0
    group_scores = defaultdict(lambda: {"score": 0, "possible": 0})

    lines.append(f"  {'Area':<30} {'Wt':>3} {'Cases':>8} {'Pass':>8} {'Pass%':>6}  {'WtScore':>8}  Status")
    lines.append(f"  {'-'*30} {'-'*3} {'-'*8} {'-'*8} {'-'*6}  {'-'*8}  {'-'*12}")

    sorted_reqs = sorted(MODERN_WEB_APP_REQUIREMENTS.items(),
                         key=lambda x: (x[1]["group"], -x[1]["weight"]))

    for area_key, info in sorted_reqs:
        if info["group"] != current_group:
            current_group = info["group"]
            lines.append(f"\n  --- {current_group} ---")

        # Exact match on category name (case-sensitive, as verified in discovery)
        match = cat_stats.get(area_key)
        weight = info["weight"]

        if match and match["total_cases"] > 0:
            pct = match["passing_cases"] / match["total_cases"] * 100
            weighted = pct * weight / 100
            total_weighted_score += weighted
            total_weighted_possible += weight
            group_scores[info["group"]]["score"] += weighted
            group_scores[info["group"]]["possible"] += weight

            if pct >= 95:   status = "EXCELLENT"
            elif pct >= 75: status = "GOOD"
            elif pct >= 50: status = "PARTIAL"
            elif pct >= 25: status = "POOR"
            elif pct > 0:   status = "CRITICAL"
            else:           status = "MISSING"

            lines.append(
                f"  {info['label']:<30} {weight:>3} {match['total_cases']:>8,} "
                f"{match['passing_cases']:>8,} {pct:>5.1f}%  "
                f"{weighted:>5.2f}/{weight:<2}  {status}"
            )
        else:
            total_weighted_possible += weight
            group_scores[info["group"]]["possible"] += weight
            lines.append(
                f"  {info['label']:<30} {weight:>3}      N/A      N/A   N/A  "
                f" 0.00/{weight:<2}  NOT TESTED"
            )

    lines.append("")
    lines.append("  --- GROUP SUMMARY ---")
    lines.append("")
    overall_pct = pct_of(total_weighted_score, total_weighted_possible)
    for group, gs in sorted(group_scores.items(),
                            key=lambda x: x[1]["score"] / x[1]["possible"] if x[1]["possible"] else 0):
        gpct = pct_of(gs["score"], gs["possible"])
        lines.append(f"  {group:<30} {gs['score']:>6.2f} / {gs['possible']:<6}  ({gpct:>5.1f}%)")
    lines.append(f"\n  {'OVERALL READINESS':<30} {total_weighted_score:>6.2f} / {total_weighted_possible:<6}  ({overall_pct:>5.1f}%)")

    # ---- 6. CSS DEEP DIVE ----
    section("6. CSS SUB-SPECIFICATION BREAKDOWN (all 80 subcategories)")
    lines.append("  Every CSS sub-spec found in the data, sorted by number of failing cases:")
    lines.append("")
    lines.append(f"  {'CSS Sub-spec':<45} {'Cases':>8} {'Pass':>8} {'Fail':>8} {'Pass%':>6}")
    lines.append(f"  {'-'*45} {'-'*8} {'-'*8} {'-'*8} {'-'*6}")

    css_data = []
    for subcat, s in subcat_stats.items():
        if subcat.startswith("css/"):
            pct = pct_of(s["passing_cases"], s["total_cases"])
            fail = s["total_cases"] - s["passing_cases"]
            css_data.append((subcat, s["total_cases"], s["passing_cases"], fail, pct))

    css_data.sort(key=lambda x: x[3], reverse=True)
    for name, total, passing, fail, pct in css_data:
        lines.append(f"  {name:<45} {total:>8,} {passing:>8,} {fail:>8,} {pct:>5.1f}%")

    # ---- 7. FAILURE TYPE BREAKDOWN BY CATEGORY ----
    section("7. FAILURE TYPE BREAKDOWN — Top 40 Categories by Failure Count")
    lines.append("  Shows WHY each category is failing: not implemented, buggy, or timing out.")
    lines.append("")
    lines.append(f"  {'Category':<25} {'TotalFail':>9} {'NotImpl':>9} {'Buggy':>9} {'Timeout':>9} {'Other':>9}")
    lines.append(f"  {'-'*25} {'-'*9} {'-'*9} {'-'*9} {'-'*9} {'-'*9}")

    for cat, s in sorted_cats[:40]:
        ftbc = failure_type_by_cat[cat]
        ni = sum(ftbc[t] for t in NOT_IMPL_TYPES)
        bg = sum(ftbc[t] for t in BUGGY_TYPES)
        to = sum(ftbc[t] for t in TIMEOUT_TYPES)
        ot = sum(ftbc[t] for t in OTHER_TYPES)
        total_f = s["failing_cases"]
        lines.append(f"  {cat:<25} {total_f:>9,} {ni:>9,} {bg:>9,} {to:>9,} {ot:>9,}")

    # ---- 8. CRITICAL GAPS ----
    section("8. CRITICAL GAPS — Categories with 0% Pass Rate (10+ cases)")
    lines.append(f"  {'Category':<40} {'Cases':>7} {'Suites':>7} {'T/O':>5} {'NULL':>5}")
    lines.append(f"  {'-'*40} {'-'*7} {'-'*7} {'-'*5} {'-'*5}")
    zero_pass = [(cat, s) for cat, s in sorted_cats
                 if s["passing_cases"] == 0 and s["total_cases"] >= 10]
    for cat, s in sorted(zero_pass, key=lambda x: x[1]["total_cases"], reverse=True):
        lines.append(
            f"  {cat:<40} {s['total_cases']:>7,} {s['total_suites']:>7,} "
            f"{s['timeout_suites']:>5,} {s['null_case_suites']:>5,}"
        )

    # ---- 9. STRONG AREAS ----
    section("9. STRONG AREAS — Pass Rate >= 75% (10+ cases)")
    lines.append(f"  {'Category':<40} {'Pass%':>6}  {'Pass':>8} / {'Total':>8}")
    lines.append(f"  {'-'*40} {'-'*6}  {'-'*8}   {'-'*8}")
    high_pass = [(cat, s) for cat, s in sorted_cats
                 if pct_of(s["passing_cases"], s["total_cases"]) >= 75
                 and s["total_cases"] >= 10]
    for cat, s in sorted(high_pass, key=lambda x: x[1]["passing_cases"] / x[1]["total_cases"], reverse=True):
        p = s["passing_cases"] / s["total_cases"] * 100
        lines.append(f"  {cat:<40} {p:>5.1f}%  {s['passing_cases']:>8,} / {s['total_cases']:>8,}")

    # ---- 10. TOP 50 WORST SUBCATEGORIES ----
    section("10. TOP 50 WORST SUBCATEGORIES (by failing case count, 10+ cases)")
    lines.append(f"  {'Subcategory':<60} {'Total':>8} {'Pass':>8} {'Fail':>8} {'Pass%':>6}")
    lines.append(f"  {'-'*60} {'-'*8} {'-'*8} {'-'*8} {'-'*6}")
    sorted_subcats = sorted(subcat_stats.items(),
                            key=lambda x: x[1]["total_cases"] - x[1]["passing_cases"],
                            reverse=True)
    shown = 0
    for subcat, s in sorted_subcats:
        if s["total_cases"] < 10:
            continue
        pct = pct_of(s["passing_cases"], s["total_cases"])
        fail = s["total_cases"] - s["passing_cases"]
        lines.append(f"  {subcat:<60} {s['total_cases']:>8,} {s['passing_cases']:>8,} {fail:>8,} {pct:>5.1f}%")
        shown += 1
        if shown >= 50:
            break

    # ---- 11. TOP FAILURE REASONS ----
    section("11. TOP 80 MOST COMMON FAILURE MESSAGES")
    sorted_reasons = sorted(failure_reasons.items(), key=lambda x: x[1], reverse=True)
    for reason, count in sorted_reasons[:80]:
        lines.append(f"  {count:>9,}x  {reason}")

    # ---- 12. CRASH DETAILS ----
    section("12. CRASH DETAILS")
    if crash_details:
        lines.append(f"  {crashing_suites} suites crashed:")
        for name in crash_details:
            lines.append(f"    {name}")
    else:
        lines.append("  No crashes detected.")

    # ---- 13. TIMEOUT SAMPLE ----
    section("13. TIMEOUT SAMPLE (first 200 timed-out suites)")
    lines.append(f"  Total timed-out suites: {timeout_suites}")
    lines.append(f"  Showing first {len(timeout_details)}:")
    lines.append("")
    for name in timeout_details:
        lines.append(f"  {name}")

    # ---- 14. PRIORITY RECOMMENDATIONS ----
    section("14. HIGH-IMPACT IMPLEMENTATION PRIORITIES")
    lines.append("  Ranked by: weight x gap% x log(failing_cases) x (1 + not_impl_ratio)")
    lines.append("  Higher not-impl ratio = easier to scope (add missing APIs vs debug behavior).")
    lines.append("")

    priority_scores = []
    for area_key, info in MODERN_WEB_APP_REQUIREMENTS.items():
        match = cat_stats.get(area_key)
        if match and match["total_cases"] > 0:
            pct = match["passing_cases"] / match["total_cases"] * 100
            gap = 100 - pct
            ftbc = failure_type_by_cat.get(area_key, {})
            ni = sum(ftbc.get(t, 0) for t in NOT_IMPL_TYPES)
            ni_ratio = ni / match["failing_cases"] if match["failing_cases"] else 0
            score = info["weight"] * gap * math.log1p(match["failing_cases"]) * (1 + ni_ratio)
            priority_scores.append((area_key, info, match, pct, ni, ni_ratio, score))

    priority_scores.sort(key=lambda x: x[6], reverse=True)

    lines.append(f"  {'#':>3} {'Area':<30} {'Wt':>3} {'Pass%':>6} {'Fail':>8} {'NotImpl':>8} {'NI%':>5}  Why")
    lines.append(f"  {'-'*3} {'-'*30} {'-'*3} {'-'*6} {'-'*8} {'-'*8} {'-'*5}  {'-'*30}")
    for i, (key, info, match, pct, ni, ni_ratio, score) in enumerate(priority_scores[:30], 1):
        # Determine primary failure reason for this category
        ftbc = failure_type_by_cat.get(key, {})
        ni_count = sum(ftbc.get(t, 0) for t in NOT_IMPL_TYPES)
        bg_count = sum(ftbc.get(t, 0) for t in BUGGY_TYPES)
        to_count = sum(ftbc.get(t, 0) for t in TIMEOUT_TYPES)
        if ni_count >= bg_count and ni_count >= to_count:
            why = "Missing APIs/features"
        elif to_count >= bg_count:
            why = "Timeouts/hangs"
        else:
            why = "Buggy implementations"
        lines.append(
            f"  {i:>3} {info['label']:<30} {info['weight']:>3} {pct:>5.1f}% "
            f"{match['failing_cases']:>8,} {ni:>8,} {ni_ratio*100:>4.0f}%  {why}"
        )

    # ---- 15. CATEGORIES NOT IN SCORECARD ----
    section("15. CATEGORIES NOT INCLUDED IN READINESS SCORECARD")
    lines.append("  These categories exist in the data but are not part of the modern web app")
    lines.append("  readiness assessment (hardware APIs, experimental features, etc.):")
    lines.append("")
    scored_keys = set(MODERN_WEB_APP_REQUIREMENTS.keys())
    unscored = [(cat, s) for cat, s in sorted_cats if cat not in scored_keys and s["total_cases"] >= 5]
    lines.append(f"  {'Category':<40} {'Cases':>7} {'Pass':>7} {'Pass%':>6}")
    lines.append(f"  {'-'*40} {'-'*7} {'-'*7} {'-'*6}")
    for cat, s in sorted(unscored, key=lambda x: x[1]["total_cases"], reverse=True):
        p = pct_of(s["passing_cases"], s["total_cases"])
        lines.append(f"  {cat:<40} {s['total_cases']:>7,} {s['passing_cases']:>7,} {p:>5.1f}%")

    lines.append("")
    lines.append("=" * 100)
    lines.append("END OF REPORT")
    lines.append("=" * 100)

    report = "\n".join(lines)
    with open(OUTPUT_FILE, "w") as f:
        f.write(report)

    print(f"\nReport written to {OUTPUT_FILE}")
    print(f"Overall pass rate: {case_pass_pct:.1f}% ({passing_cases:,}/{total_cases:,} cases)")
    print(f"Adjusted (no encoding): {case_pass_pct_no_enc:.1f}% ({passing_cases_no_enc:,}/{total_cases_no_enc:,} cases)")


if __name__ == "__main__":
    main()
