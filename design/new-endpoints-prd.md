# CVE Report, Domains and Captured Files: Product Requirements Document

Issue: [#24](https://github.com/honeydbio/honeydb-python/issues/24).

## Problem
- The API has endpoints for the monthly CVE report, malicious domains and captured files. The client and CLI can't call them.

## Goals
1. Every one of those endpoints has a client method and a CLI command.
2. An invalid argument fails before a request, so it costs no quota.

## Non-goals
- Parsing or reshaping responses. The client returns the JSON as sent.
- Undocumented endpoints.

## User stories
### 1. CVE report
Acceptance criteria:
- `cve_report(period=None, limit=None)` and `honeydb cve-report [--period] [--limit]` follow the same argument rules as the ASN risk report.

### 2. Domains
Acceptance criteria:
- The full list, the index, the root domains and one domain's history are each reachable.
- A value that is not a domain name is rejected. It can never reach another endpoint.

### 3. Captured files
Acceptance criteria:
- The summary, one day, one file by SHA-256, and one address's files are each reachable.
- Impossible dates, malformed hashes and non-IPv4 addresses are rejected.
- The docs say that names and URLs in the data come from attackers.

## Release
- Ships in 2.4.0.
