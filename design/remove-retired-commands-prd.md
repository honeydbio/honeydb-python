# Remove the Retired ipinfo and netinfo Commands: Product Requirements Document

Issue: [#23](https://github.com/honeydbio/honeydb-python/issues/23). API change: honeydb-web#367.

## Problem
- `ipinfo*` and `netinfo*` methods and commands call endpoints that answer `410 Gone`. Every call fails.
- The README and `example.py` still recommend them, so new users hit an error first.

## Goals
1. Nothing in the package calls a retired endpoint.
2. Users of a removed name can find its replacement in the README.

## Non-goals
- Wrappers under the old names. The replacements return different JSON, so an alias would hide a change of shape.
- The `payload-history` commands. Their endpoints still answer.

## User stories
### 1. Working examples
**As a** new user, **I want** every documented example to work, **so that** I can trust the README.

Acceptance criteria:
- No `ipinfo` or `netinfo` command, method or constant remains. `ip --netinfo` and `ip_netinfo()` stay.
- `example.py` runs only live endpoints.

### 2. A clear way to migrate
**As an** existing user, **I want** to know what replaces a removed call, **so that** I can fix my script.

Acceptance criteria:
- The README lists each removed method and command with its replacement.

## Release
- Ships in 2.4.0, which is not published yet. Removing calls that always fail was a minor release in 2.3.0 too.
