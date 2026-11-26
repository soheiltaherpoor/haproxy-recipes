# 06 TCP passthrough by SNI

Several TLS services behind one public port 443, each keeping its own certificate and private key. HAProxy only reads the server name and forwards the bytes.

Worth knowing:

- Clients that send no SNI (very old clients, connections by IP) match nothing and are closed. Add a `default_backend` if you must serve them.
- HAProxy cannot add headers, redirect or filter by path here: it never sees the HTTP traffic.
- The backend sees HAProxy's address, not the client's. Use `send-proxy-v2` and a backend that accepts the PROXY protocol, or accept the loss.
- TLS 1.3 Encrypted Client Hello hides the name from this method; it is not widely deployed yet.

Tested: two names reach two different backends; an unknown name is closed.
