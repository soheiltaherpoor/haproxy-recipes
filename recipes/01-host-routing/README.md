# 01 Host routing, health checks, timeouts

Route by `Host` header to separate backends, take dead servers out automatically, and return a clear 404 for unknown hosts.

Change: the host names in the two `acl` lines, the `server` lines, and the health-check URI.

Worth knowing:

- `hdr(host),field(1,:)` strips the port, so `app.example.com:8080` still matches. IPv6 literal hosts are not handled.
- `fall 2 rise 1 inter 2s` detects a dead server in about 4 seconds. For slow-starting apps use a larger `inter` and add `slowstart 30s` to the server line.
- `timeout http-keep-alive 15s` and `timeout tunnel 1h` are the two timeouts that most often explain "large file cut off" and "WebSocket drops after 30 s" tickets.

Tested: round-robin across two servers, a second host on its own backend, 404 for unknown hosts, `X-Forwarded-For` and `X-Forwarded-Proto` reaching the backend, failover when a server stops and recovery when it returns.
