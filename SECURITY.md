# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 0.2.x | ✅ latest release |
| < 0.2  | ❌ published as `filepilot-cli` |

## Reporting a vulnerability

Orderness operates directly on your files, so we take safety seriously.

- **Do not open a public GitHub issue for security vulnerabilities.**
- Prefer [GitHub Private Vulnerability Reporting](https://github.com/Jallah-lj/orderness/security/advisories/new)
  on this repository.
- If that is unavailable, email the maintainers via the contact listed on the
  repository's GitHub profile with the subject line `[SECURITY] orderness`.

Please include:

1. A description of the issue and its impact.
2. Steps to reproduce (a minimal file tree + command sequence is ideal).
3. Affected version(s) and platform (Windows / macOS / Linux).

## What we consider in scope

- Any path where Orderness could delete, overwrite, or corrupt user data
  without explicit confirmation.
- Path traversal or symlink handling flaws.
- Command injection or unsafe shell use (there should be none).
- Unsafe handling of transaction manifests or configuration files.

## Response

We aim to acknowledge reports within 5 working days and to ship a fix or
mitigation for confirmed high-impact issues promptly, with coordinated
disclosure after a patch is available.
