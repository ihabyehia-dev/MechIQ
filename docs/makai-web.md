# MAKAI photographic multi-page local preview

MAKAI is the customer-facing automotive discovery platform, Mech AI is its structured assistant, and MechIQ remains the Python engine and repository. This is an educational research preview, not a commercial release.

## Run locally

From the repository root with Python 3.12 or newer:

    python -m mechiq.makai_web --photos

The optional --photos flag downloads public licensed JPEG photographs once to .local/makai-photos. Subsequent runs can omit it. The separate command python -m mechiq.makai_photos installs or retries missing photos. No vehicle data or searches are sent to Wikimedia. Its servers receive ordinary connection metadata only during this explicit install. The browser loads local assets only. Missing photos are labeled rather than replaced with fake product imagery. The local HTTP server is not production grade. Never expose it to a network.

Open the exact printed loopback URL. Tracking/query parameters are accepted on GET routes. Ctrl+C stops the server.

## Navigation and functionality

- Distinct URL routes: /, /parts, /parts/category/{category}, /parts/{component}, /performance, /garage, /diagnostics, /favorites, /compare, /search, /about and /credits. Unknown paths return a real HTTP 404 and a friendly page.
- White-led design with blue, orange, red, violet and green category accents, image-first cards, responsive navigation and manually controlled horizontal collections.
- Fifteen component types across ten categories. Dedicated component detail pages, search, category filters and name sorting.
- Favorites and comparison selections persist locally via browser storage; compare up to four types. Recently viewed items and one vehicle draft are in memory for this tab. No accounts or durable vehicle records.
- Global search and client-side history support deep links and refresh. The existing Mech AI session survives internal navigation. Expanding opens the actual /diagnostics workspace; the case remains in server memory and a reload loses access to the current tab's case.
- Existing safety screening, adaptive questions, urgent reporting, evidence and revision enforcement remain. Free text is recorded, not interpreted. No language model, validated diagnostic engine, confirmed component faults, live inventory, prices, verified fitment or checkout.

## Photography and provenance

The catalog.json manifest lists each of the 18 photographic sources, author, selected license, original file page, thumbnail size, alt text and usage identifier. The /credits page renders the same register, and image captions link to it. All images are illustrative; they are not exact products for sale. No manufacturer endorsement is implied. Wikimedia thumbnails may be resized and images are cropped for display. Share-alike licenses apply to any adapted photo, not the unrelated application code. Original photographs remain under their listed licenses.

The install script retrieves only fixed manifest filenames from the Wikimedia media host, validates HTTPS redirects, size and JPEG signature, reuses local cached assets and does not run automatically unless requested. If rate-limited or offline, retry later. It does not guarantee source availability or image decoder integrity. Browser tests separately require a successfully decoded hero photograph. This is an initial set of available real photographs, not a complete studio photography catalog.

## Design research

- Tire Rack (https://www.tirerack.com/): vehicle-first discovery and visual categories inform the dedicated catalog and garage entry points.
- Wikimedia Commons source pages: actual component photographs and individually documented licensing, rather than fictional commercial inventory.
- MDN dialog (https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/dialog): native keyboard-accessible dialogs for the floating assistant, with a dedicated nonmodal diagnostics page.
- Python http.server (https://docs.python.org/3.12/library/http.server.html): local-only, explicit route allowlist and same-origin API.

The earlier competitive diagnostic research remains applicable. No competitor design or asset was copied. Further visual audit, browser accessibility verification, real supplier data, expanded photography, persistent garage, validated knowledge and LLM adapters remain future work. Brand availability is not verified.

## Verification

Run python -m unittest discover -s tests -v. The browser workflow installs public photo assets, runs Chromium desktop/mobile journeys including real routes, search, favorites, comparison, adaptive diagnostics and urgent escalation, and saves screenshots. A passing workflow is not a substitute for visual inspection; do not claim a screenshot was inspected unless it was actually viewed.
