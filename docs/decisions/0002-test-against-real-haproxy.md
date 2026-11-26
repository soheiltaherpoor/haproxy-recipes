# 2. Test against a real HAProxy, with fake backends in Python

Status: accepted

## Context

`haproxy -c` proves the syntax, not the behaviour: whether the allowlist fails closed, whether the forged header is ignored, whether drain really stops new sessions.

## Decision

The tests start the official HAProxy image with `--network host`, plus small Python HTTP/TLS servers on 127.0.0.1 that report which backend answered and echo the request headers. Every recipe must pass `haproxy -c`; behaviour is asserted with real requests. Python standard library only. CI runs HAProxy 2.8 and 3.0, the two long-term-support lines in current use.

## Consequences

- Tests need a Linux Docker engine. They are skipped with a message elsewhere, and `REQUIRE_DOCKER=1` turns the skip into a failure so CI cannot pass by skipping.
- The tests bind ports 80, 443, 8081, 8082, 8404, 8888, 9443 and 9444 on the host.
- Not covered: real certificate authorities, real CDNs, high load and failure modes that need a network between HAProxy and the backends.
