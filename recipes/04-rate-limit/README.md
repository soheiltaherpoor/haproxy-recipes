# 04 Rate limiting

Two limits per client IP: more than 20 requests in 10 seconds gets 429, and more than 5 requests to `/login` in a minute gets 429 with a longer `Retry-After`.

Change: the thresholds (`gt 20`, `gt 5`), the windows (`10s`, `1m`) and the login path.

Worth knowing:

- Rejected requests still count, so a client that keeps hammering stays blocked. HAProxy estimates the rate over a sliding window that can take up to two windows to clear, so a client has to stop completely for about 20 seconds (general limit) before it is served again.
- Behind a CDN or another proxy every request has the proxy's address. Combine with recipe 03 (`set-src`) first, or you will rate-limit the whole CDN as one client.
- Stick tables live in memory and are lost on restart. A reload keeps them only when peers are configured.
- Many users behind one NAT share one IP. Raise the limits for sites with large offices or mobile carriers.

Tested: requests below the threshold pass; sustained bursts get 429 with `Retry-After`; after the client stops for two windows it is served again; the login limit triggers without blocking other paths.
