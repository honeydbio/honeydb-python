# PRD: Remove retired ThreatFox / URLhaus threat lists from the client

- **Issue:** honeydbio/honeydb-python#19
- **Related:** honeydb-ops#568, #569; honeydb-web#489
- **Type / Goal:** Maintenance / Tech Debt

## Problem

abuse.ch now requires an Auth-Key for its exports, and the free tier is
not-for-profit only. HoneyDB has retired the ThreatFox and URLhaus lists
(retired 2026-12-02). After the web deploy:

- `is_threatfox` and `is_url_haus` no longer appear in `threat_info.threat_lists`.
- `/api/ip/<ip>/threatinfo/threatfox`, `/api/ip/<ip>/threatinfo/url-haus` and
  the legacy `/api/ipinfo/{threatfox,url-haus}/<ip>` return **HTTP 410** with the
  body: "This threat list was retired on 2026-12-02; its upstream feed is no
  longer available."

The client still advertises `threatfox` as a valid `ipinfo` source. Callers who
use it get a 410 for a list that no longer exists.

## Users

- Python library users calling `Client.ipinfo_source("threatfox", ip)` or reading
  `IPINFO_SOURCES`.
- CLI users running `honeydb ipinfo <ip> --source threatfox`.

## User stories

1. As a library user, I want `IPINFO_SOURCES` to list only live sources, so that
   I don't build UI or validation around a retired list.
2. As a CLI user, I want `--source` to offer only live sources, so that
   `--help` and tab completion don't suggest a dead list.
3. As a maintainer, I want the 410 behavior for retired lists covered by a test,
   so that a regression in error handling is caught.

## Requirements

- Remove `threatfox` from `IPINFO_SOURCES` (`honeydb/api/client.py`, ~line 49).
- Remove `threatfox` from the README `ipinfo --source` list (~line 114).
- Search for any other `url_haus` / `url-haus` / `urlhaus` references. The initial
  scan of the repo (excluding `.git`) found none besides the two above.
- Do not record the retirement or the 410 anywhere in docs (operator decision).
  The 410 behavior is covered by a test only.
- Bump the package version to 2.3.0 (operator decision).
- No new endpoints and no new methods. `ip_threatinfo()` calls
  `/ip/<ip>/threatinfo` and is unaffected.

## Acceptance criteria

- `"threatfox" in IPINFO_SOURCES` is `False`, and `ipinfo_source` raises `ValueError`
  for `"threatfox"`, `"url-haus"` and `"url_haus"` before making a request.
- `honeydb ipinfo <ip> --source threatfox` is rejected by argparse as an invalid
  choice, and `--help` does not list it.
- The README source list matches `IPINFO_SOURCES` exactly.
- A test shows that a 410 raises `HoneyDBError` with `status_code == 410`.
- `pyproject.toml` and `honeydb.__version__` both say 2.3.0.
- A grep for `threatfox|url.?haus` over tracked files, excluding `design/`,
  matches only the new tests.
- Tests pass and cover the removed source.

## Out of scope

- A dedicated exception class for 410.
- Removing list names from API response parsing (the client passes JSON
  through unchanged).
- Publishing a release.

## Risks and edge cases

- **Breaking change for callers of `threatfox`.** They now get a local
  `ValueError` instead of a server 410. The list is dead either way, so this is
  acceptable. The version bump is a minor release (2.3.0).
- **Timing.** Resolved: the web deploy is already out.

## Decisions (confirmed by the operator)

1. The honeydb-web#489 deploy is already out.
2. No retirement note or changelog entry anywhere.
3. Minor version bump to 2.3.0.

## Success metric

No reference to the retired lists remains in the client's public surface or
docs.
