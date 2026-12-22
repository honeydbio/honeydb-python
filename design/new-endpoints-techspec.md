# CVE Report, Domains and Captured Files: Technical Specification

PRD: `design/new-endpoints-prd.md`. Issue #24.

## Client (`honeydb/api/client.py`)
| Method | Path |
| --- | --- |
| `cve_report(*, period, limit)` | `/cve-report` |
| `domains()` | `/domains` |
| `domains_index()` | `/domains/index` |
| `domains_root_domains()` | `/domains/root-domains` |
| `domain(domain)` | `/domains/<domain>` |
| `captured_files()` | `/captured-files` |
| `captured_files_daily(day)` | `/captured-files/daily/<day>` |
| `captured_files_sample(sha256)` | `/captured-files/sample/<sha256>` |
| `ip_captured_files(ip)` | `/ip/<ip>/captured-files` |

- `period` and `limit` reuse the ASN risk validators.
- **New validators** raise `ValueError` before any request, and match the whole value (`\Z`, never `$`):
  - **domain:** the API's own rule. Two or more labels of letters, digits and inner hyphens, 63 characters each, 253 in total, with an optional trailing dot. This also rejects `index`, `root-domains` and `..`, which would reach another path.
  - **day:** `YYYY-MM-DD` and a real calendar date.
  - **sha256:** 64 hexadecimal characters, sent in lowercase.
  - **ip:** canonical IPv4, through the standard library.

## CLI (`honeydb/cli.py`)
- `cve-report [--period YYYY-MM] [--limit N|all]`
- `domains [<domain> | --index | --root-domains]`
- `captured-files [--day YYYY-MM-DD | --sha256 HASH]`
- `ip <ip> --captured-files`
- The alternatives are mutually exclusive.

## Tests
- Each method and command: exact path and query.
- Each validator: rejected values, trailing newline included, and no request made.
- Exclusive options exit with code 2.

## Docs
- README: examples, command table, method list, and the untrusted-data note.
