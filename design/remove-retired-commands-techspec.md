# Remove the Retired ipinfo and netinfo Commands: Technical Specification

PRD: `design/remove-retired-commands-prd.md`. Issue #23.

## Steps
1. **Client:** delete the `ipinfo` and `netinfo` sections and `IPINFO_SOURCES`, and its exports in `honeydb/__init__.py` and `honeydb/api/__init__.py`.
2. **CLI:** delete both commands, their handlers and the import.
3. **Tests:** delete the tests of the removed calls.
   - Keep the check that a 410 raises `HoneyDBError` without retries, moved to a live method.
   - Add a test that the names are gone from every surface, and that both commands exit with code 2.
4. **README:** remove the rows and notes, add "Upgrading to 2.4" with the replacement table, and fix the v1 migration note that points to `netinfo lookup`.
5. **`example.py`:** use `ip_threatinfo` and `asn`.

## Decisions
- **D1:** no deprecated aliases; see the PRD's non-goals.
- **D2:** stays in 2.4.0 with #21.
