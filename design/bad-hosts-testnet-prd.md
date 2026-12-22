# Bad Hosts TEST-NET Option: Product Requirements Document

Issue: [#21](https://github.com/honeydbio/honeydb-python/issues/21). API change: honeydb-agent#1413.

## Problem
- The HoneyDB bad-hosts API now leaves out addresses in the RFC 5737 documentation blocks (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) by default. `testnet=include` keeps them.
- The Python client and CLI can't send that parameter, and their docs don't mention the new default.

## Goals
1. The client and the CLI can request the unfiltered list on every bad-hosts variant, as JSON or CSV.
2. The docs state the default and how to change it.

## Non-goals
- Filtering TEST-NET addresses in the client. The API does it.
- `/api/bad-hosts-7d` and `/api/bad-hosts-daily`: the client does not expose them.

## User stories
### 1. Existing calls don't change
**As a** library user, **I want** current calls to work as before, **so that** upgrading is safe.

Acceptance criteria:
- With `testnet` not given, no `testnet` parameter is sent.
- Positional arguments keep their meaning.

### 2. Include TEST-NET addresses from Python
Acceptance criteria:
- `bad_hosts(testnet="include")` and `bad_hosts_by_service("SSH", testnet="include")` send the parameter, with and without `mydata`.
- It combines with `format="csv"`.
- Any value other than `exclude` or `include` raises `ValueError` before a request is made.

### 3. Include TEST-NET addresses from the CLI
Acceptance criteria:
- `honeydb bad-hosts --testnet include` works with `--service`, `--mydata` and `--format csv`.
- An unsupported value exits with code 2, and no request is made.
- `--help` and the README describe the option and the default.

## Release
- Minor version bump to 2.4.0. Publishing to PyPI stays an operator step.
