# 1. One standalone config per recipe

Status: accepted

## Context

HAProxy snippets copied from blog posts usually depend on a global section, defaults and backends that are not shown, and break when pasted into a different file.

## Decision

Each recipe directory holds a complete `haproxy.cfg` that starts as it is, plus the data files it reads (allowlists, maintenance page). The `global` and `defaults` sections are repeated in every recipe, on purpose.

## Consequences

- A recipe can be validated and tested in isolation, and read from top to bottom.
- Combining recipes means merging by hand. The READMEs say which ones interact (for example 03 before 04 behind a CDN).
- Common settings are duplicated, so a change to the shared parts has to be made eight times.
