"""Summarize a k6 CSV result file (k6 run --out csv=loadtest/results.csv ...).

Reports each 60s steady-load window of loadtest.js separately, plus per-endpoint
latency over the whole run.

Usage: python3 loadtest/analyze.py [loadtest/results.csv]
"""
import csv
import sys
from collections import defaultdict

PATH = sys.argv[1] if len(sys.argv) > 1 else 'loadtest/results.csv'

# Steady windows in loadtest.js, in seconds from the start of the test.
WINDOWS = [
    ('25 it/s', 30, 90),
    ('50 it/s', 120, 180),
    ('100 it/s', 210, 270),
    ('150 it/s', 300, 360),
]


def pct(values, p):
    if not values:
        return float('nan')
    values = sorted(values)
    k = (len(values) - 1) * p / 100
    lo = int(k)
    hi = min(lo + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


reqs = []  # (t, duration_ms, status, name)
with open(PATH, newline='') as f:
    for row in csv.DictReader(f):
        if row['metric_name'] == 'http_req_duration':
            reqs.append((float(row['timestamp']), float(row['metric_value']),
                         row.get('status', ''), row.get('name', '')))

if not reqs:
    sys.exit(f'No http_req_duration rows in {PATH}')

t0 = min(r[0] for r in reqs)
total_s = max(r[0] for r in reqs) - t0 + 1


def ok(status):
    return status.startswith('2')


def describe(rows, seconds):
    d = [r[1] for r in rows]
    errors = [r for r in rows if not ok(r[2])]
    codes = defaultdict(int)
    for r in errors:
        codes[r[2] or 'none'] += 1
    return (f"{len(rows) / seconds:7.1f} req/s  "
            f"errors {100 * len(errors) / max(len(rows), 1):5.2f}% {dict(codes) or ''}  "
            f"p50 {pct(d, 50):6.1f} ms  p95 {pct(d, 95):6.1f} ms  "
            f"p99 {pct(d, 99):6.1f} ms  max {max(d):7.1f} ms")


print(f'File: {PATH}')
print(f'Total: {len(reqs)} requests over {total_s:.0f}s')
print('  ' + describe(reqs, total_s))
print('\nSteady-load windows (60s each):')
for label, start, end in WINDOWS:
    rows = [r for r in reqs if start <= r[0] - t0 < end]
    if rows:
        print(f'  {label:>9}: ' + describe(rows, end - start))

print('\nPer endpoint (whole run):')
by_name = defaultdict(list)
for r in reqs:
    by_name[r[3]].append(r)
for name, rows in sorted(by_name.items()):
    print(f'  {name:<22} n={len(rows):6d}  ' + describe(rows, total_s).split('req/s')[1].strip())
