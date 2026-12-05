# Tech Spec: Remove retired ThreatFox / URLhaus threat lists from the client

- **Issue:** honeydbio/honeydb-python#19
- **PRD:** `design/remove-retired-threat-lists-prd.md`
- **Branch:** `feature/19-remove-retired-threat-lists`

## Summary

The client's only references to the retired lists are the `threatfox` entry in
`IPINFO_SOURCES` and the README list of `ipinfo --source` values. Removing the
entry from the constant is enough to change library validation and the CLI
`--source` choices, because both read the constant. This is a small change to
one constant, the README and the tests. No new code paths are needed.

## Findings from the codebase scan

- `honeydb/api/client.py` (~line 41-51): `IPINFO_SOURCES` tuple contains
  `"threatfox"`. It has no `url-haus` or `url_haus` entry.
- `Client.ipinfo_source` (~line 736) validates `source` against `IPINFO_SOURCES`
  and raises `ValueError("Unknown ipinfo source ...")` before any HTTP request.
  The error message lists the sources, so it updates itself.
- `honeydb/cli.py` (~line 441): `ipinfo --source` uses `choices=IPINFO_SOURCES`.
  It updates itself.
- `IPINFO_SOURCES` is re-exported from `honeydb/api/__init__.py` and
  `honeydb/__init__.py`. No change is needed there.
- `Client._raise_for_status` (~line 351) maps 401/403, 404 and 429 to typed
  exceptions. Any other failure, including 410, raises the base `HoneyDBError`
  with `status_code` set. No change is needed. A 410 needs no special class.
- `Client.ip_threatinfo` calls `/ip/<ip>/threatinfo`. There is no per-list
  `threatinfo/<list>` method, so nothing to remove there.
- README references: line ~113-114 (`ipinfo --source` values, includes
  `threatfox`). The "Error handling" section is at ~line 175.
- Tests: `tests/test_client.py` ~lines 102-110 cover `ipinfo_source` valid and
  invalid cases. `tests/test_cli.py` ~line 162 covers `ipinfo --source tor`.
  Nothing references `threatfox` today.
- There is no `CHANGELOG.md`, and the README has no changelog section.
  The version `2.2.0` is in `pyproject.toml` and `honeydb/__init__.py`.
- No other `threatfox`, `url_haus`, `url-haus` or `urlhaus` references exist
  outside `.git` and the built `dist/` artifacts (which are not edited).

## Design decisions

1. **Remove, don't deprecate.** The upstream endpoints return 410 permanently,
   so keeping the name in the constant gains nothing. Callers get a local
   `ValueError` that lists the valid sources.
2. **No dedicated 410 exception.** The existing `HoneyDBError` already carries
   `status_code`. Adding a class for one retired endpoint is out of scope.
3. **No retirement note is recorded anywhere** (operator decision). The README
   source list is corrected, but no README note or `CHANGELOG.md` is added. The
   410 behavior is documented only by a test.
4. **Minor version bump to 2.3.0** (operator decision), in both
   `pyproject.toml` and `honeydb/__init__.py`. The PR description calls out
   that removing a public `IPINFO_SOURCES` member is technically breaking.

## Implementation steps

1. **Edit `honeydb/api/client.py`.** Delete the `"threatfox"` line from the
   `IPINFO_SOURCES` tuple. Keep the order of the remaining entries and the
   trailing `"blocklist_net_ua"`. Do not touch the docstring comment above the
   tuple unless it mentions the removed list (it does not).
2. **Edit `README.md`, source list.** In the sentence that begins
   "`ipinfo --source` values:", remove `threatfox` so the list reads exactly:
   `bogon`, `tor`, `sansip`, `ciarmy`, `et-compromised`, `project-honeypot`,
   `pallebone`, `blocklist_net_ua`. Re-wrap the line if needed. It must match
   `IPINFO_SOURCES` in the same order.
3. **Bump the version to 2.3.0.** Change `version` in `pyproject.toml` (line 7)
   and `__version__` in `honeydb/__init__.py` (line 20) from `2.2.0` to
   `2.3.0`. No other file contains the version string. Do not add a README note
   or a `CHANGELOG.md`.
4. **Add tests to `tests/test_client.py`** next to the existing
   `test_ipinfo_source_*` tests:
   - One test asserting `"threatfox"` is not in `IPINFO_SOURCES`.
   - One parametrized test calling `ipinfo_source` with `"threatfox"`,
     `"url-haus"` and `"url_haus"`, asserting `ValueError` matching
     "Unknown ipinfo source" and `requests_mock.called is False`.
   - One test that mocks a 410 on a `/ipinfo/...` path (any valid source) with
     the retirement message body ("This threat list was retired on 2026-12-02;
     its upstream feed is no longer available.") and asserts `HoneyDBError` is
     raised with `status_code == 410` and that the body text is in `response`.
     410 is not in the retry `status_forcelist`, so no retries or sleeps occur.
     This test is the only record of the 410 behavior, so give it a docstring
     saying why it exists.
     Use the existing `client`, `requests_mock` and `BASE` fixtures and follow
     the style of neighbouring tests.
5. **Add a test to `tests/test_cli.py`** next to `test_ipinfo_source`: run
   `["ipinfo", "1.2.3.4", "--source", "threatfox"]` and assert the CLI exits
   with a usage error (`SystemExit` with code 2). Reuse the
   `run` helper and mirror how other tests in that file assert argparse errors.
   If no such pattern exists, use `pytest.raises(SystemExit)` and check the
   exit code.
6. **Verify.** Run `make test`, `make lint` and `make format-check`. All must
   pass. Then run a case-insensitive search for `threatfox|url.?haus` over
   tracked files, excluding `design/` (these docs) and the untracked `dist/`.
   Only the new tests may match. Run `honeydb ipinfo --help` and confirm
   `threatfox` is not listed.
7. **Project board.** Move issue #19 to `In Progress` before editing code
   (the `github-issue` skill; the `gh` token has the `project` scope).
8. **Commit** on `feature/19-remove-retired-threat-lists` with a message in the
   style of recent commits (for example "Remove retired ThreatFox/URLhaus
   threat lists (#19)") and the commit attribution trailer from the session
   instructions. Commit the `design/` documents too. Push the branch.
9. **Open a PR** to `master` that links #19. The description states the
   behavior change (local `ValueError` instead of a server 410), that this is
   technically breaking and why the bump is minor, and that the web deploy
   (honeydb-web#489) is already out. End it with the PR attribution line from
   the session instructions. Then move #19 to `In Review`. Do not merge.

## Non-functional considerations

- **Compatibility:** Behavior change for `threatfox` callers only: a local
  `ValueError` instead of a server 410. Treated as acceptable because the list
  is dead server-side.
- **Security / performance:** None.
- **Extensibility:** Future retirements follow the same pattern: delete the
  entry from `IPINFO_SOURCES` and update the README list.

## Decisions confirmed by the operator

- **D1:** The honeydb-web#489 deploy is already out, so the client change loses
  nothing that still works.
- **D2:** No retirement note or changelog entry is recorded anywhere.
- **D3:** Bump the version to 2.3.0.

## Assumptions

- **A1:** `url-haus` and `url_haus` were never in `IPINFO_SOURCES`, so there is
  nothing to remove for URLhaus. The tests guard against re-adding them.

## Open questions

- None.

## Out of scope

- A dedicated 410 exception, publishing a release, and editing `dist/`.
