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
- Useful starting alerts: `haproxy_backend_up == 0`, `haproxy_server_up == 0` for more than a few minutes, and a rising `haproxy_backend_http_responses_total{code="5xx"}` rate.

Tested: `/metrics` returns frontend, backend and per-server series; `be_app` and both servers report up; `/stats` renders.
