# MAKINA local account API

This is an opt-in backend milestone, not a completed sign-in interface or a
public authentication service. The website, diagnostic sessions and guest
catalog remain usable without an account database. Keep the development server
bound to its existing loopback address. Do not expose or tunnel it to a network.

## Storage and startup

Select an existing private, operator-owned directory outside the checkout. On
POSIX restrict that directory to the operator (0700); the database must be a
regular private file (0600). On Windows configure equivalent private ACLs
before launch; the mode checks cannot verify Windows ACLs. Keep the database
and its SQLite sidecars out of source control and shared or cloud-synced folders.

The legacy launch module accepts an explicit `--account-db` argument pointing
to the database file in that directory. There is no default account database and
no automatic initialization during `--check`. Do not use a real account password
that is reused elsewhere. The account API does not send credentials, profiles or
tokens to model providers, search providers or diagnostic cases.

## API contract

All four routes accept only POST JSON, the exact printed loopback Host and
Origin, and the custom `X-MAKINA-CSRF: 1` header. The existing request-body size
limit and duplicate-key rejection apply. There are no cross-origin allowances.
All responses use `Cache-Control: no-store`.

| Route | JSON body | Authentication | Success |
| --- | --- | --- | --- |
| `/api/account/register` | `username`, `password` | None | 201, account username |
| `/api/account/login` | `username`, `password` | None | 200, account username and opaque token |
| `/api/account/me` | Empty object | Bearer token | 200, account username |
| `/api/account/logout` | Empty object | Bearer token | 200, `logged_out: true` |

Use `Authorization: Bearer <token>` for the authenticated routes. Tokens are
not accepted in URLs, JSON bodies or cookies. Store the token only in page
memory; never write it to browser storage, logs or chat. A full page reload
requires a fresh login. Do not poll the profile to keep a session alive; check
it during actual authenticated interactions. Logout revokes the presented
token server-side; other independently issued sessions remain independent.
The local HTTP preview deliberately avoids ambient cookies because cookies do
not isolate mutually distrusting services on different ports of one host.
This is a constrained local design, not a replacement for HTTPS and secure
HttpOnly cookies or a reviewed production authentication architecture.

Sessions expire after 30 minutes of inactivity or eight hours total, whichever
comes first. A detected backward clock movement revokes sessions and blocks new
credential attempts until time recovers. Schema version 3 revokes legacy
sessions on migration and preserves accounts, attempt budgets and clock state.
The persistent database-wide limits remain five registrations and ten logins
per minute; at most two credential operations run concurrently in one server
process. These are conservative local safeguards, not distributed abuse control.

The account API has no customer-facing login screen yet. Checkout, BLATA,
account history, garage and other authenticated resources must resolve the
account from a validated server-side token, never trust a client owner ID.
The HTTP server is not suitable for public use or hostile local processes.

## References

- OWASP Session Management Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
- OWASP Cross-Site Request Forgery Prevention Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html
- OWASP Password Storage Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
- RFC 6265, section 8.5: https://www.rfc-editor.org/rfc/rfc6265.html#section-8.5
- Python SQLite transaction documentation: https://docs.python.org/3.13/library/sqlite3.html
