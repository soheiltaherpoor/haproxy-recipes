# 07 Access log and peak users

A single-line, space-separated access log, and `peak_users.py`, which reports the busiest windows by number of distinct client IPs. It answers "how many people use this at once?" from the log you already have, without an analytics tool.

```sh
python3 peak_users.py /var/log/haproxy.log --window 300 --backend be_app --date 2026-11-26
python3 peak_users.py sample.log --top 3     # output below
docker logs haproxy 2>&1 | python3 peak_users.py --json
```

Example (`sample.log`, illustrative data):

```text
window_start_utc      distinct_ips
2026-11-26T10:05:00Z  8
2026-11-26T10:10:00Z  4
2026-11-26T10:00:00Z  3
```

Run it nightly from cron and append the output to a file to keep a history of daily peaks.

Worth knowing:

- Distinct IPs are an approximation of users: office NAT merges many people into one IP, mobile users change IPs. Behind a CDN, set the real client address first (recipe 03) or every request will show the CDN's address.
- Windows are fixed buckets (`epoch - epoch % window`), not sliding windows, so a burst that straddles a boundary is split in two.
- Syslog prefixes are tolerated; lines that do not match the format are skipped, and counted in `--json` output.
- If you change `log-format`, change the pattern in `peak_users.py` with it.
