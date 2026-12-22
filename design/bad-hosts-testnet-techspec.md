# Bad Hosts TEST-NET Option: Technical Specification

PRD: `design/bad-hosts-testnet-prd.md`. Issue #21.

## Design
1. **Constant** (`honeydb/api/client.py`): add `BAD_HOSTS_TESTNET`, a tuple of `exclude` and `include`, next to `BAD_HOSTS_FORMATS`. Export it where `BAD_HOSTS_FORMATS` is: the client module's `__all__` and `honeydb/__init__.py`.
2. **Validator:** add `_validate_testnet`, following `_validate_format`. `None` passes through. A non-string or unknown value raises `ValueError` starting with "Unknown testnet value".
3. **`bad_hosts`:** add a keyword-only `testnet`, default `None`.
   - Validate `format`, then `testnet`, before any request.
   - CSV requests send `format` and, when given, `testnet`.
   - JSON and `mydata` requests send `testnet` only when given.
4. **`bad_hosts_by_service`:** add the same keyword-only argument and rule.
5. **Sending rule:** `None` sends nothing. An explicit `exclude` is sent as given, so the caller's choice survives a future change of the API default.
6. **CLI** (`honeydb/cli.py`): add `--testnet` to `bad-hosts`, with choices from the constant and no default. Pass it to both client methods. argparse rejects other values with exit code 2.
7. **README:** update the usage example, the command table, the notes below it, the library section and the method list.
8. **Version:** 2.4.0 in `pyproject.toml` and `honeydb/__init__.py`.

## Tests
- **Client:**
  - `exclude` and `include` on all four paths: exact path and exact query.
  - Not given: empty query.
  - CSV with `include`: both parameters are sent.
  - `mydata=True` with `format="csv"`: `testnet` is sent, `format` is not.
  - Invalid values (`only`, `INCLUDE`, empty, an integer, a list) raise on both methods, with and without `mydata`, and make no request.
  - The argument is keyword-only on both methods.
  - The constant is exported everywhere `BAD_HOSTS_FORMATS` is.
- **CLI:**
  - `--testnet include` on all four variants, and with `--format csv`.
  - An invalid value exits 2 without a request.
  - `--help` lists the option.

## Release
- Publishing to PyPI is an operator step after merge.
