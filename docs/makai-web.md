# MAKAI local web preview

MAKAI is the customer-facing platform; Mech AI is its assistant; MechIQ remains the Python engine and repository. This is the first local web vertical slice, not a commercial release.

Run Python 3.12+ from the repository root:

    python -m mechiq.makai_web

Open http://127.0.0.1:8765 (the printed address). Stop with Ctrl+C. Use --port 0 to request a free local port. The existing CLI remains available.

The catalog contains illustrative component types and text, not supplier inventory, verified compatibility or real prices. Search, category filters, in-tab favorites and component details are functional. The vehicle draft offers make/model/year for confirmation during the structured interview. The assistant talks to the existing Python engine over a same-origin JSON API. It offers structured questions, broad inspection areas and active evidence reports. Expand the dialog for the context and evidence panels. A report of an urgent indicator takes priority over other answers and is latched for the case. Free text is not interpreted; the urgent reporting control is explicit.

Privacy: the application uses process-memory cases and in-tab draft/favorite state. Closing/reloading loses the tab's access token; restarting the local server clears cases. The server allows at most 32 cases, and limits event and request sizes. There is no account, external service, LLM, supplier database, upload, real vehicle connection or commercial checkout. No production deployment is supported. Python's development HTTP server is not production-grade; the fixed loopback bind and origin checks are a limited local boundary, not a multi-user security architecture.

## Research register (initial tranche, 2026-12-14)

| Reference | Observed pattern | MAKAI decision |
|---|---|---|
| [RockAuto help](https://www.rockauto.com/help/?page=1) | Vehicle hierarchy and part discovery | Start with component search and a separate vehicle draft; don't invent fitment. |
| [Tire Rack FAQ](https://www.tirerack.com/FAQ/index.jsp) | Fitment relies on known vehicle measurements | Unverified fitment is labeled, not assumed. |
| [Bosch ESI[tronic]](https://www.boschaftermarket.com/me/en/equipment/ecu-diagnosis/esitronic/) | Guided troubleshooting and manufacturer data | Use the existing safe question engine; licensed manufacturer data is future work. |
| [BlueDriver](https://us.bluedriver.com/) | Contextual scan reports and freeze-frame records | Display actual reported evidence; future read-only import must preserve provenance. |
| [ChatGPT mobile guide](https://help.openai.com/en/articles/7885016-chatgpt-ios-app-faq%23.eps) | Separate conversation history and current session | Retain a transcript during the active tab; no persistent history yet. |
| [MDN dialog](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/dialog) | Native dialog, explicit dismissal and focus management | Use native dialogs, keyboard controls, and return focus. |
| [Python HTTP server documentation](https://docs.python.org/3.12/library/http.server.html) | Standard library development server is not production-grade | Keep the first slice dependency-free and local; evaluate a hardened API framework before hosting. |

These are product/documentation observations, not a full competitive visual audit. No competitor assets, data or code are copied. Hero artwork is original vector illustration. Brand availability remains unverified.

## Verification and next steps

Run python -m unittest discover -s tests -v. Tests exercise real state transitions, evidence, stale revisions, urgent latching, event limits, static assets, request limits and origin checks. The separate browser workflow installs a pinned Playwright test dependency and runs a real Chromium desktop/mobile journey against the local server, generating screenshot artifacts. To run it locally, install playwright==1.66.0, run python -m playwright install chromium, and run python -m browser_tests.makai_smoke. The screenshots still need human visual review; do not interpret a smoke test as a complete accessibility or design audit.

Next: browser-based regression tests and visual QA; persistent local garage and case lifecycle with fresh safety checks; catalog expansion and supplier-data contracts; evidence-linked hypotheses; verified knowledge sources; optional model adapters; production architecture and security review.
