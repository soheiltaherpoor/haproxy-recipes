# 08 Metrics and stats page

The built-in Prometheus exporter at `/metrics` and the HTML stats page at `/stats`, kept off the public listener and out of the access log.

Prometheus scrape config:

```yaml
scrape_configs:
  - job_name: haproxy
    static_configs:
      - targets: ["127.0.0.1:8404"]
```

Worth knowing:

- The exporter ships with HAProxy 2.4 and later when built with it (the official Docker images and distribution packages are). Check with `haproxy -vv | grep -i promex`.
- `stats enable` without credentials is read-only, but still leaks your topology. Do not bind it to a public address.
- Useful starting alerts: `haproxy_server_status{state="UP"} == 0` for more than a few minutes (a server that is not up), the same on `haproxy_backend_status` (nothing usable in a backend), and a rising `rate(haproxy_backend_http_responses_total{code="5xx"}[5m])`. The built-in exporter reports state as `*_status{state="UP"}`; the `*_up` names belong to the older external exporter.

Tested: `/metrics` returns frontend, backend and per-server series; `be_app` and both servers report state UP; `/stats` renders.
