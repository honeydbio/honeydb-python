# CVE Report, Domains and Captured Files: Tech Spec Review

Reviews `design/new-endpoints-techspec.md`. Issue #24.

## Findings
1. **Path normalisation (medium).** `requests` resolves `..` in a path, so an unchecked domain could reach another endpoint with the caller's credentials. **Resolution:** the domain rule needs two labels and no empty label; a test covers `..`.
2. **Large responses (low).** The uncapped CVE report and the domain lists are big. **Resolution:** the README example passes `--limit`.
3. **File names in terminals (low).** Attacker text could hold control characters. The CLI prints JSON, which escapes them. **Resolution:** no change.

## PRD coverage
- All acceptance criteria are covered. No open questions for the operator.
