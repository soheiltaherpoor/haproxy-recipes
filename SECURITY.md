# Security policy

If you find a vulnerability in a recipe or in the test tooling, please report it privately through GitHub's "Report a vulnerability" button on the Security tab of this repository, rather than in a public issue.

The recipes are starting points, not hardened products. All addresses are documentation ranges (RFC 5737) and `example.com` names; replace them before use. Never commit certificates or private keys; `.gitignore` excludes `certs/`, `*.pem` and `*.key`.
