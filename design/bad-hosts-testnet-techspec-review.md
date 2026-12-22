# Bad Hosts TEST-NET Option: Tech Spec Review

Reviews `design/bad-hosts-testnet-techspec.md` against its PRD and the code. Issue #21.

## Findings
1. **Export surfaces (low).** The spec left open whether `honeydb/api/__init__.py` exports the constant. It does not export `BAD_HOSTS_FORMATS`.
   - **Resolution:** the spec now names two surfaces, the client module and the package root.
2. **`testnet` with an ignored `format` (low).** With `mydata=True` the client drops `format="csv"`. `testnet` must still be sent there, because the API honors it on every variant.
   - **Resolution:** covered by a new test.

## Performance and concurrency
- No extra requests and no shared state. Nothing to address.

## PRD coverage
- All acceptance criteria map to a design item and a test. No open questions for the operator.
