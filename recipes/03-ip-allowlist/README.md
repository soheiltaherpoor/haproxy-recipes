# 03 IP allowlist, CDN-aware

Only addresses in `allowlist.lst` can reach the protected host; everyone else gets 403. If a CDN sits in front, the real client address is taken from its header, but only for requests that actually come from the CDN.

Change: the protected host name, the two list files, and the header name.

Worth knowing:

- The lists are read at start and on reload. After editing: `systemctl reload haproxy`.
- If the CDN itself is not in `cdn_ranges.lst`, every request appears to come from the CDN and is denied. That is the safe failure.
- Keep the CDN range list current; providers publish changes.
- Health checks and in-cluster proxies (for example Traefik pod IPs in a private range) need their own entry in `allowlist.lst`, or the protected backend returns 403 to them.

Tested: protected host denies by default and the public host stays open; a forged header from a non-CDN source is ignored; a listed address is allowed; behind a trusted CDN range the header decides, both for allowed and denied clients, and a missing header means deny.
