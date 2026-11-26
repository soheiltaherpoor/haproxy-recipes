#!/usr/bin/env python3
"""Peak number of distinct client IPs per time window, from HAProxy logs.

Reads lines written with the log-format in haproxy.cfg:

    <epoch> <client-ip> <frontend> <backend>/<server> <status> <bytes> <total-ms> "<request>"

Lines may carry a syslog prefix before the epoch; anything that does not match is ignored.
Standard library only.
"""
import argparse
import collections
import datetime as dt
import json
import re
import sys

LINE = re.compile(
    r'(?:^|[\s:])(?P<ts>\d{10}) (?P<ip>[0-9A-Fa-f:.]+) (?P<frontend>\S+) '
    r'(?P<backend>[^/\s]+)/(?P<server>\S+) (?P<status>\d{3}) (?P<bytes>\d+) '
    r'(?P<ms>-?\d+) "(?P<request>.*)"\s*$'
)


def parse_line(line):
    """Return a dict for a matching log line, else None."""
    m = LINE.search(line)
    if not m:
        return None
    rec = m.groupdict()
    rec["ts"] = int(rec["ts"])
    rec["status"] = int(rec["status"])
    return rec


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def windows(lines, window=300, backend=None, frontend=None, date=None):
    """Map window start (epoch) to the set of distinct client IPs seen in it."""
    buckets = collections.defaultdict(set)
    skipped = 0
    for line in lines:
        rec = parse_line(line)
        if rec is None:
            skipped += 1
            continue
        if backend and rec["backend"] != backend:
            continue
        if frontend and rec["frontend"] != frontend:
            continue
        if date and iso(rec["ts"])[:10] != date:
            continue
        buckets[rec["ts"] - rec["ts"] % window].add(rec["ip"])
    return buckets, skipped


def main(argv=None, stdin=None, stdout=None):
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("files", nargs="*", help="log files (default: standard input)")
    p.add_argument("--window", type=int, default=300, help="window length in seconds (default 300)")
    p.add_argument("--backend", help="only count requests served by this backend")
    p.add_argument("--frontend", help="only count requests received by this frontend")
    p.add_argument("--date", help="only count this UTC day, YYYY-MM-DD")
    p.add_argument("--top", type=int, default=1, help="show the N busiest windows (default 1)")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    args = p.parse_args(argv)

    def lines():
        if not args.files:
            yield from stdin
            return
        for name in args.files:
            with open(name, encoding="utf-8", errors="replace") as fh:
                yield from fh

    buckets, skipped = windows(lines(), args.window, args.backend, args.frontend, args.date)
    if not buckets:
        print("no matching log lines", file=sys.stderr)
        return 1
    ranked = sorted(buckets.items(), key=lambda kv: (-len(kv[1]), kv[0]))[: max(args.top, 1)]
    if args.json:
        json.dump(
            {
                "window_seconds": args.window,
                "windows": len(buckets),
                "skipped_lines": skipped,
                "top": [{"start": iso(ts), "distinct_ips": len(ips)} for ts, ips in ranked],
            },
            stdout,
        )
        stdout.write("\n")
    else:
        print("window_start_utc      distinct_ips", file=stdout)
        for ts, ips in ranked:
            print(f"{iso(ts)}  {len(ips)}", file=stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
