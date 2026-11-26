"""Test harness: small Python backends plus a real HAProxy in Docker.

HAProxy runs with --network host so recipes can keep their 127.0.0.1 backends and
port 80/443 binds unchanged. This needs a Linux Docker engine (GitHub Actions runners are one).
"""
import contextlib
import http.client
import json
import os
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECIPES = ROOT / "recipes"
IMAGE = os.environ.get("HAPROXY_IMAGE", "haproxy:2.8")
NAME = "haproxy-recipes-test"
CONF_DIR = "/usr/local/etc/haproxy"


def _docker_available():
    try:
        return subprocess.run(["docker", "info"], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


DOCKER = _docker_available()
if os.environ.get("REQUIRE_DOCKER") and not DOCKER:
    raise RuntimeError("REQUIRE_DOCKER is set but Docker is not available")
needs_docker = unittest.skipUnless(DOCKER, "Docker not available (set REQUIRE_DOCKER=1 to turn this into an error)")

_cert_dir = None


def make_cert():
    """One self-signed certificate per test run: crt.pem, key.pem and site.pem (both, for HAProxy)."""
    global _cert_dir
    if _cert_dir is None:
        d = Path(tempfile.mkdtemp(prefix="hr-cert-"))
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
             "-keyout", str(d / "key.pem"), "-out", str(d / "crt.pem"), "-days", "2",
             "-subj", "/CN=app.example.com", "-addext", "subjectAltName=DNS:app.example.com"],
            check=True, capture_output=True,
        )
        (d / "site.pem").write_text((d / "crt.pem").read_text() + (d / "key.pem").read_text())
        _cert_dir = d
    return _cert_dir


class Backend:
    """A tiny HTTP(S) server that answers {"backend": name, "path": ..., "headers": {...}}."""

    def __init__(self, name, port, tls=False):
        self.name, self.port, self.tls = name, port, tls
        self.server = None

    def _handler(self):
        name = self.name

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                if self.path == "/healthz":
                    body = b"ok"
                else:
                    body = json.dumps({
                        "backend": name,
                        "path": self.path,
                        "headers": {k.lower(): v for k, v in self.headers.items()},
                    }).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        return Handler

    def start(self):
        class Server(ThreadingHTTPServer):
            allow_reuse_address = True
            daemon_threads = True

        self.server = Server(("127.0.0.1", self.port), self._handler())
        if self.tls:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            cert = make_cert()
            ctx.load_cert_chain(cert / "crt.pem", cert / "key.pem")
            self.server.socket = ctx.wrap_socket(self.server.socket, server_side=True)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None


class HAProxy:
    """A recipe copied to a temp dir (so tests can edit it) and run in a container."""

    def __init__(self, recipe, files=None, edits=None):
        self.dir = Path(tempfile.mkdtemp(prefix="hr-"))
        self.cfg = self.dir / "cfg"
        self.run = self.dir / "run"
        shutil.copytree(RECIPES / recipe, self.cfg)
        self.run.mkdir()
        (self.cfg / "certs").mkdir(exist_ok=True)
        shutil.copy(make_cert() / "site.pem", self.cfg / "certs" / "site.pem")
        for name, text in (files or {}).items():
            (self.cfg / name).write_text(text)
        cfg = self.cfg / "haproxy.cfg"
        text = cfg.read_text()
        for old, new in (edits or {}).items():
            assert old in text, f"edit target not found: {old!r}"
            text = text.replace(old, new)
        cfg.write_text(text)

    def _mount(self):
        return f"{self.cfg}:{CONF_DIR}:ro"

    def check(self):
        return subprocess.run(
            ["docker", "run", "--rm", "--user", "root", "-v", self._mount(), IMAGE,
             "haproxy", "-c", "-f", f"{CONF_DIR}/haproxy.cfg"],
            capture_output=True, text=True, timeout=180,
        )

    def running(self):
        r = subprocess.run(["docker", "inspect", "-f", "{{.State.Running}}", NAME], capture_output=True, text=True)
        return r.stdout.strip() == "true"

    def logs(self):
        r = subprocess.run(["docker", "logs", NAME], capture_output=True, text=True)
        return r.stdout + r.stderr

    def start(self, port=80):
        subprocess.run(["docker", "rm", "-f", NAME], capture_output=True)
        r = subprocess.run(
            ["docker", "run", "-d", "--name", NAME, "--network", "host", "--user", "root",
             "-v", self._mount(), "-v", f"{self.run}:/var/run/haproxy", IMAGE],
            capture_output=True, text=True,
        )
        if r.returncode:
            raise RuntimeError("docker run failed: " + r.stderr)
        deadline = time.time() + 20
        while time.time() < deadline:
            if not self.running():
                raise RuntimeError("haproxy exited:\n" + self.logs())
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                return
            except OSError:
                time.sleep(0.2)
        raise RuntimeError(f"haproxy never opened port {port}:\n" + self.logs())

    def stop(self):
        subprocess.run(["docker", "rm", "-f", NAME], capture_output=True)
        shutil.rmtree(self.dir, ignore_errors=True)

    def admin(self, command):
        """Send one command to the runtime API socket and return the reply."""
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(5)
        s.connect(str(self.run / "admin.sock"))
        s.sendall((command + "\n").encode())
        out = b""
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            out += chunk
        s.close()
        return out.decode()


@contextlib.contextmanager
def running(recipe, port=80, **kwargs):
    hp = HAProxy(recipe, **kwargs)
    try:
        hp.start(port)
        yield hp
    finally:
        hp.stop()


def _unverified():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    ctx.options |= getattr(ssl, "OP_IGNORE_UNEXPECTED_EOF", 0)
    return ctx


def get(port, path="/", host="app.example.com", headers=None, tls=False, timeout=5):
    """GET through HAProxy; returns (status, lower-cased headers, body bytes)."""
    if tls:
        conn = http.client.HTTPSConnection("127.0.0.1", port, timeout=timeout, context=_unverified())
    else:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request("GET", path, headers={"Host": host, **(headers or {})})
        r = conn.getresponse()
        body = r.read()
        return r.status, {k.lower(): v for k, v in r.getheaders()}, body
    finally:
        conn.close()


def backend_of(body):
    return json.loads(body)["backend"]


def wait_for(predicate, timeout=20, step=0.3, what="condition"):
    """Poll until predicate() is truthy; connection errors count as 'not yet'."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if predicate():
                return
        except (OSError, http.client.HTTPException, ValueError):
            pass
        time.sleep(step)
    raise AssertionError(f"timed out waiting for {what}")


def tls_backend_name(port, sni, timeout=5):
    """Open a TLS connection with the given SNI, fetch /, return which backend answered."""
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as raw:
        with _unverified().wrap_socket(raw, server_hostname=sni) as s:
            s.sendall(f"GET / HTTP/1.1\r\nHost: {sni}\r\nConnection: close\r\n\r\n".encode())
            data = b""
            try:
                while True:
                    chunk = s.recv(4096)
                    if not chunk:
                        break
                    data += chunk
            except ssl.SSLEOFError:
                pass
    return json.loads(data.split(b"\r\n\r\n", 1)[1])["backend"]
