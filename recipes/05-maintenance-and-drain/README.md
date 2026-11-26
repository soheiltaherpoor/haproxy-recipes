# 05 Maintenance and draining

Take one server out for an upgrade without cutting off users, and show a proper 503 page when nothing is left.

Runtime commands (needs `socat`):

```sh
echo "set server be_app/app1 state drain" | socat stdio /var/run/haproxy/admin.sock   # no new sessions
echo "set server be_app/app1 state ready" | socat stdio /var/run/haproxy/admin.sock   # back in rotation
echo "disable server be_app/app1"         | socat stdio /var/run/haproxy/admin.sock   # fully out
echo "enable server be_app/app1"          | socat stdio /var/run/haproxy/admin.sock
```

Worth knowing:

- `drain` lets existing sessions finish and stops new ones, except clients with persistence to that server.
- The maintenance page is read at start. Edit it, then reload HAProxy.
- Create `/var/run/haproxy` before starting (systemd packages usually do).
- Runtime changes are lost on restart; the config file stays the source of truth.

Tested: draining one server sends all traffic to the other; setting it ready brings it back; disabling both returns 503 with the maintenance page and `Retry-After`; enabling restores service.
