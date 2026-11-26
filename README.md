# haproxy-recipes

[![CI](https://github.com/soheiltaherpoor/haproxy-recipes/actions/workflows/ci.yml/badge.svg)](https://github.com/soheiltaherpoor/haproxy-recipes/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Eight standalone HAProxy configs for the jobs that come up in every company, each checked with `haproxy -c` and exercised with real requests on HAProxy 2.8 and 3.0 in CI.

## Why

Most HAProxy examples are fragments. These are complete files you can start, read top to bottom and change, with the traps written down: the keep-alive value that cuts large downloads short, the CDN header that anyone can forge, the rate limit that blocks a whole office, the maintenance page that cannot be edited without a reload.

## Recipes

| Recipe | What it gives you |
|---|---|
| [01 Host routing](recipes/01-host-routing) | Route by `Host`, health checks, failover, timeouts that matter, 404 for unknown hosts |
| [02 TLS termination](recipes/02-tls-termination) | TLS 1.2+, HTTP/2, 301 to HTTPS, HSTS, certificate renewal over port 80 |
| [03 IP allowlist](recipes/03-ip-allowlist) | Allowlist from a file, correct client IP behind a CDN, forged headers ignored |
| [04 Rate limit](recipes/04-rate-limit) | Per-IP limit with 429 and `Retry-After`, plus a stricter `/login` limit |
| [05 Maintenance and drain](recipes/05-maintenance-and-drain) | Drain a server through the runtime API, 503 maintenance page when none are left |
| [06 TCP SNI passthrough](recipes/06-tcp-sni-passthrough) | Several TLS services on one port 443 without terminating TLS |
| [07 Access log and peak users](recipes/07-access-log-and-peak-users) | One parseable log line per request and a script for peak distinct users per window |
| [08 Metrics and stats](recipes/08-metrics-and-stats) | Prometheus endpoint and stats page on a loopback listener |

Each directory has `haproxy.cfg`, a short README (what to change, what bites) and the files it reads.

## Try one

```sh
# Needs Docker on Linux. Two throwaway backends on 127.0.0.1:8081 and :8082 are all it expects.
python3 -m http.server 8081 --bind 127.0.0.1 &
python3 -m http.server 8082 --bind 127.0.0.1 &
docker run --rm --network host -v "$PWD/recipes/01-host-routing:/usr/local/etc/haproxy:ro" haproxy:2.8
curl -H 'Host: app.example.com' http://127.0.0.1/
```

Validate a recipe without starting it:

```sh
docker run --rm -v "$PWD/recipes/03-ip-allowlist:/usr/local/etc/haproxy:ro" haproxy:2.8 haproxy -c -f /usr/local/etc/haproxy/haproxy.cfg
```

For recipe 02 mount a `certs/` directory with a `.pem` file; for 05 mount a directory at `/var/run/haproxy`.

## How it is tested

`make check` (and CI) runs, for every recipe, `haproxy -c`; then starts the real HAProxy image next to small Python backends and asserts behaviour: routing and failover, redirects and TLS parameters, deny and allow paths including a forged header, 429 responses and recovery, drain and maintenance, SNI routing, log-line parsing, and metrics content. `make unit` runs only the log-parser tests and needs no Docker. See [ADR 2](docs/decisions/0002-test-against-real-haproxy.md).

## Limitations

- Configs are written for HAProxy 2.8 and 3.0. Older versions may reject some directives (`http-request return` needs 2.2 or later, the Prometheus exporter 2.4 or later).
- The tests need a Linux Docker engine and free host ports (80, 443, 8081, 8082, 8404, 8888, 9443, 9444). On macOS or Windows run them in CI or in a Linux VM.
- Not covered by tests: real certificate authorities, real CDNs, load, and anything that needs a network between HAProxy and the backends.
- Addresses and names are placeholders (RFC 5737 ranges, `example.com`). Replace them and review before production use.

## Design decisions

[docs/decisions](docs/decisions): standalone configs, real-HAProxy tests, fail closed.

## License

MIT, see [LICENSE](LICENSE).
