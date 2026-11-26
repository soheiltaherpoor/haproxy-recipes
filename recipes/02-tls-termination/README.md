# 02 TLS termination

HTTPS with TLS 1.2+ only, HTTP/2, a 301 from HTTP to HTTPS, HSTS, and an escape hatch so Let's Encrypt renewals keep working on port 80.

Setup: put one `*.pem` file per certificate (certificate chain, then private key, in one file) in `certs/` and mount that directory at `/usr/local/etc/haproxy/certs/`. Do not commit it; `.gitignore` already excludes it.

Worth knowing:

- Renewal tools write a new file; reload HAProxy afterwards (`systemctl reload haproxy`). A reload keeps existing connections.
- `no-tls-tickets` trades a little resumption speed for forward secrecy unless you rotate ticket keys.
- HSTS is sticky in browsers. Test with a short `max-age` first.

Tested: redirect keeps host, path and query; ACME path is not redirected; HTTPS returns the backend response with HSTS and `X-Forwarded-Proto: https`; HTTP/2 is negotiated; the negotiated TLS version is 1.2 or higher.
