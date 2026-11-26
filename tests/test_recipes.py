"""Every recipe must pass `haproxy -c`; the ones with behaviour worth proving are exercised with real requests."""
import json
import re
import socket
import ssl
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import (RECIPES, Backend, HAProxy, backend_of, get, needs_docker, running,  # noqa: E402
                     tls_backend_name, wait_for)

b1 = Backend("b1", 8081)
b2 = Backend("b2", 8082)
acme = Backend("acme", 8888)
tls_a = Backend("tls-a", 9443, tls=True)
tls_b = Backend("tls-b", 9444, tls=True)
ALL = [b1, b2, acme, tls_a, tls_b]


def setUpModule():
    for b in ALL:
        b.start()


def tearDownModule():
    for b in ALL:
        b.stop()


def app_up(port=80, host="app.example.com", **kw):
    wait_for(lambda: get(port, host=host, **kw)[0] == 200, what=f"{host} to answer 200")


@needs_docker
class AllRecipes(unittest.TestCase):
    def test_every_recipe_passes_haproxy_check(self):
        recipes = sorted(p for p in RECIPES.iterdir() if (p / "haproxy.cfg").exists())
        self.assertGreaterEqual(len(recipes), 8)
        for recipe in recipes:
            with self.subTest(recipe=recipe.name):
                hp = HAProxy(recipe.name)
                try:
                    r = hp.check()
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                finally:
                    hp.stop()


@needs_docker
class HostRouting(unittest.TestCase):
    def test_routing_headers_and_failover(self):
        with running("01-host-routing"):
            app_up()
            seen = {backend_of(get(80)[2]) for _ in range(10)}
            self.assertEqual(seen, {"b1", "b2"}, "round robin should use both servers")

            status, _, body = get(80, host="api.example.com")
            self.assertEqual((status, backend_of(body)), (200, "b2"))

            status, _, body = get(80, host="app.example.com:8080")
            self.assertEqual(status, 200, "a port in the Host header must still match")

            status, _, body = get(80, host="nope.example.com")
            self.assertEqual((status, body), (404, b"unknown host"))

            headers = json.loads(get(80)[2])["headers"]
            self.assertEqual(headers["x-forwarded-for"], "127.0.0.1")
            self.assertEqual(headers["x-forwarded-proto"], "http")

            b1.stop()
            try:
                wait_for(lambda: {backend_of(get(80)[2]) for _ in range(6)} == {"b2"}, what="b1 to leave rotation")
            finally:
                b1.start()
            wait_for(lambda: "b1" in {backend_of(get(80)[2]) for _ in range(6)}, what="b1 to return")


@needs_docker
class TlsTermination(unittest.TestCase):
    def test_redirect_hsts_alpn_acme(self):
        with running("02-tls-termination"):
            status, headers, _ = get(80, path="/some/path?x=1")
            self.assertEqual(status, 301)
            self.assertEqual(headers["location"], "https://app.example.com/some/path?x=1")

            status, _, body = get(80, path="/.well-known/acme-challenge/token")
            self.assertEqual((status, backend_of(body)), (200, "acme"), "ACME path must not be redirected")

            app_up(443, tls=True)
            status, headers, body = get(443, tls=True)
            self.assertEqual(status, 200)
            self.assertIn("strict-transport-security", headers)
            self.assertEqual(json.loads(body)["headers"]["x-forwarded-proto"], "https")

            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            ctx.set_alpn_protocols(["h2", "http/1.1"])
            with socket.create_connection(("127.0.0.1", 443), timeout=5) as raw:
                with ctx.wrap_socket(raw, server_hostname="app.example.com") as s:
                    self.assertEqual(s.selected_alpn_protocol(), "h2")
                    self.assertIn(s.version(), {"TLSv1.2", "TLSv1.3"})


@needs_docker
class IpAllowlist(unittest.TestCase):
    ADMIN = "admin.example.com"

    def test_default_deny_and_forged_header(self):
        with running("03-ip-allowlist"):
            wait_for(lambda: get(80, host="public.example.com")[0] == 200, what="public host")
            self.assertEqual(get(80, host=self.ADMIN)[0], 403, "client not on the list must be denied")
            self.assertEqual(get(80, host="public.example.com")[0], 200, "unprotected host stays open")
            forged = {"CF-Connecting-IP": "203.0.113.5"}  # an allowed address, claimed by a non-CDN client
            self.assertEqual(get(80, host=self.ADMIN, headers=forged)[0], 403, "header must be ignored off-CDN")

    def test_listed_client_is_allowed(self):
        with running("03-ip-allowlist", files={"allowlist.lst": "127.0.0.1\n"}):
            wait_for(lambda: get(80, host=self.ADMIN)[0] == 200, what="allowed client")

    def test_behind_trusted_cdn(self):
        files = {"cdn_ranges.lst": "127.0.0.0/8\n", "allowlist.lst": "198.51.100.7\n"}
        with running("03-ip-allowlist", files=files):
            wait_for(lambda: get(80, host="public.example.com")[0] == 200, what="public host")
            ok = get(80, host=self.ADMIN, headers={"CF-Connecting-IP": "198.51.100.7"})
            self.assertEqual(ok[0], 200)
            bad = get(80, host=self.ADMIN, headers={"CF-Connecting-IP": "203.0.113.99"})
            self.assertEqual(bad[0], 403)
            self.assertEqual(get(80, host=self.ADMIN)[0], 403, "no header from the CDN means deny")


@needs_docker
class RateLimit(unittest.TestCase):
    def test_general_limit_and_recovery(self):
        with running("04-rate-limit"):
            wait_for(lambda: get(80)[0] == 200, what="app")
            results = [get(80) for _ in range(40)]
            statuses = [r[0] for r in results]
            self.assertTrue(all(s == 200 for s in statuses[:15]), statuses)
            self.assertIn(429, statuses, "a burst of 40 requests must hit the limit")
            limited = next(r for r in results if r[0] == 429)
            self.assertEqual(limited[1]["retry-after"], "10")
            # The rate estimate decays over up to two windows, and rejected requests keep it high,
            # so stop completely for two full windows before trying again.
            time.sleep(21)
            self.assertEqual(get(80)[0], 200, "client is served again after the client backs off")

    def test_login_limit_does_not_block_other_paths(self):
        with running("04-rate-limit"):
            wait_for(lambda: get(80)[0] == 200, what="app")
            statuses = [get(80, path="/login")[0] for _ in range(8)]
            self.assertEqual(statuses[:4], [200] * 4, statuses)
            self.assertEqual(statuses[-1], 429, statuses)
            self.assertEqual(get(80, path="/login")[1]["retry-after"], "60")
            self.assertEqual(get(80, path="/other")[0], 200)


@needs_docker
class MaintenanceAndDrain(unittest.TestCase):
    def test_drain_then_maintenance_page(self):
        edits = {"mode 660": "mode 666"}  # test only: the runner user must reach the socket
        with running("05-maintenance-and-drain", edits=edits) as hp:
            app_up()
            hp.admin("set server be_app/app1 state drain")
            wait_for(lambda: {backend_of(get(80)[2]) for _ in range(8)} == {"b2"}, what="drain")
            hp.admin("set server be_app/app1 state ready")
            wait_for(lambda: "b1" in {backend_of(get(80)[2]) for _ in range(8)}, what="app1 back")

            hp.admin("disable server be_app/app1")
            hp.admin("disable server be_app/app2")
            status, headers, body = get(80)
            self.assertEqual(status, 503)
            self.assertIn(b"maintenance", body.lower())
            self.assertEqual(headers["retry-after"], "120")

            hp.admin("enable server be_app/app1")
            hp.admin("enable server be_app/app2")
            app_up()


@needs_docker
class TcpSniPassthrough(unittest.TestCase):
    def test_sni_routing(self):
        with running("06-tcp-sni-passthrough", port=443):
            wait_for(lambda: tls_backend_name(443, "a.example.com") == "tls-a", what="a backend")
            self.assertEqual(tls_backend_name(443, "b.example.com"), "tls-b")
            self.assertEqual(tls_backend_name(443, "A.EXAMPLE.COM"), "tls-a", "SNI match is case-insensitive")
            with self.assertRaises(OSError):
                tls_backend_name(443, "unknown.example.com")


@needs_docker
class AccessLog(unittest.TestCase):
    def test_log_line_matches_parser(self):
        sys.path.insert(0, str(RECIPES / "07-access-log-and-peak-users"))
        import peak_users

        with running("07-access-log-and-peak-users") as hp:
            app_up()
            get(80, path="/hello")
            wait_for(lambda: any("/hello" in ln for ln in hp.logs().splitlines()), what="log line", timeout=10)
            recs = [r for r in map(peak_users.parse_line, hp.logs().splitlines()) if r]
            hello = [r for r in recs if r["request"] == "GET /hello HTTP/1.1"]
            self.assertEqual(len(hello), 1, hp.logs())
            r = hello[0]
            self.assertEqual((r["ip"], r["frontend"], r["backend"], r["status"]), ("127.0.0.1", "fe_app", "be_app", 200))
            self.assertLess(abs(r["ts"] - time.time()), 30)
            buckets, _ = peak_users.windows(hp.logs().splitlines(), 300, backend="be_app")
            self.assertEqual(max(len(v) for v in buckets.values()), 1)


@needs_docker
class Metrics(unittest.TestCase):
    @staticmethod
    def series(body, metric, **labels):
        """True if a sample of `metric` with these labels (any order, extra labels allowed) has value 1."""
        for line in body.splitlines():
            if line.startswith(metric + "{") and line.endswith(" 1"):
                if all(f'{k}="{v}"' in line for k, v in labels.items()):
                    return True
        return False

    def test_prometheus_and_stats(self):
        with running("08-metrics-and-stats"):
            app_up()
            last = {}

            def ready():
                last["body"] = get(8404, path="/metrics")[2].decode()
                return all(self.series(last["body"], "haproxy_server_status", proxy="be_app", server=n, state="UP")
                           for n in ("app1", "app2"))

            try:
                wait_for(ready, what="both servers up in /metrics")
            except AssertionError:
                body = last.get("body", "")
                sample = [ln for ln in body.splitlines() if "_status" in ln and "be_app" in ln and not ln.startswith("#")]
                self.fail(f"servers not reported UP; {len(body)} bytes of metrics; status series:\n" + "\n".join(sample[:15]))
            body = last["body"]
            self.assertTrue(self.series(body, "haproxy_backend_status", proxy="be_app", state="UP"))
            self.assertIn("haproxy_frontend_http_requests_total", body)
            status, _, page = get(8404, path="/stats")
            self.assertEqual(status, 200)
            self.assertIn(b"Statistics Report", page)


if __name__ == "__main__":
    unittest.main()
