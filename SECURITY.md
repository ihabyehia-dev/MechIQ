# Security policy

MechIQ is a research prototype, not a validated automotive diagnosis or roadworthiness system. Do not use it to make safety-critical driving or repair decisions.

## Reporting

For suspected security vulnerabilities, use the repository's Security tab and its private vulnerability reporting form when available. Do not publish credentials, exploit payloads, personal information, or sensitive vehicle records in public issues. If private reporting is unavailable, open a minimal issue asking the maintainer for a private reporting channel, without disclosing the vulnerability.

Include the affected commit, expected and observed behavior, and a minimal synthetic reproduction. Remove API tokens, VINs, registration numbers, and other personal or proprietary data from examples. Do not test against vehicles or systems without authorization.

## Scope

Report issues such as unsafe input handling, unintended network access, secret exposure, code execution, and safety-gate bypasses. Synthetic software tests do not establish clinical or automotive diagnostic accuracy. A safe software result is not permission to drive.

No supported production release exists yet. Security reports are welcome, but no response or remediation service-level agreement is promised.
