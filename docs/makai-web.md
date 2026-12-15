# MAKINA: conversational Mech AI and the black website

MAKINA is the consumer interface, Mech AI is the automotive assistant, and MechIQ
is the existing evidence and safety engine. This remains a loopback-only research
preview. The UI, model connection, and optional web search have separate readiness
states; a functioning website is not proof that an LLM or live search is connected.

## Start the website on Windows

Use Python 3.12 or newer. From the existing checkout in PowerShell:

```powershell
cd "$HOME\MAKINA"
git pull --ff-only origin main
python -m mechiq.makai_web --photos
```

Open **http://127.0.0.1:8765/** and keep PowerShell running. Stop the previous server
with Ctrl+C before restarting. The `--photos` flag downloads the 18 credited
photographs once; subsequent launches can omit it. The catalog is illustrative,
with no commercial inventory or verified fitment.

The website works without a model, but its offline component explanations and
safety responses are deliberately limited. Connect a model for open-ended
conversation. The header identifies offline or unavailable connections honestly.

## Connect a real local language model

Install [Ollama](https://ollama.com/download). Quit an already running Ollama
instance before starting the daemon with cloud features disabled. In a separate
PowerShell window:

```powershell
$env:OLLAMA_NO_CLOUD = "1"
ollama serve
```

Verify its startup log reports cloud features disabled. Setting the variable in
MAKINA alone cannot reconfigure an already running daemon.

In the MAKINA PowerShell window, first inspect installed models:

```powershell
$env:OLLAMA_NO_CLOUD = "1"
ollama list
```

Use an exact installed local model tag. For example, if `qwen2.5:7b` is not already
installed and the computer has sufficient resources, explicitly download it:

```powershell
ollama pull qwen2.5:7b
```

This is a substantial model download; MAKINA never downloads weights automatically.
Model quality, speed, and memory requirements depend on the selected model and
computer. See the model provider's [model information](https://ollama.com/library/qwen2.5).
No model weights are distributed in this repository.

Configure and start the application:

```powershell
$env:MAKAI_MODEL = "qwen2.5:7b"
python -m mechiq.makai_web
```

Alternatively pass `--model qwen2.5:7b`. The provider contacts only the trusted
local Ollama daemon at `127.0.0.1:11434`, verifies the exact installed GGUF model,
and rejects cloud-tagged models. The app's health check verifies availability,
not the quality of generated answers or the privacy behavior of another process.

## Enable real web search

The implemented search adapter uses the **Brave Search API**. It requires a valid
search API key and the corresponding provider access. There is no Google scraping,
no browser-visible key, and no assumption that a ChatGPT subscription supplies an
application API credential.

Obtain a key through the [official Brave Search API documentation](https://api-dashboard.search.brave.com/documentation/guides/authentication).
Enter it locally without putting its value into shell history or source files:

```powershell
$searchKey = Read-Host "Brave Search API key" -AsSecureString
$env:BRAVE_API_KEY = [System.Net.NetworkCredential]::new("", $searchKey).Password
Remove-Variable searchKey
$env:MAKAI_SEARCH_PROVIDER = "brave"
python -m mechiq.makai_web --check
python -m mechiq.makai_web
```

The check probes local model availability and, when configured, performs one real
Brave search for public NHTSA recall information. It prints readiness without
printing the key. A successful check is not an automotive accuracy evaluation.
If it reports the model is not ready, verify the daemon and installed model tag.
A search authentication, quota, timeout, or no-results failure is reported honestly.

`BRAVE_API_KEY` enables Brave by default unless `MAKAI_SEARCH_PROVIDER=off` or
`--search off` explicitly disables it. Use this for entirely local operation:

```powershell
python -m mechiq.makai_web --search off
```

`.env.example` lists supported settings for reference. The application reads
process environment variables; it does not automatically load a `.env` file.

### Search and privacy boundary

- The application sends focused queries to `https://api.search.brave.com`; it does
  not send the full conversation automatically. Relevant vehicle/market details
  can be included. Obvious VINs, email addresses, labelled plates, and long phone-
  like identifiers are removed. This is minimization, not a complete PII detector.
- The adapter uses a fixed HTTPS host, fixed endpoint, strict response bounds,
  short timeouts, and at most one retry for transient gateway failures. It never
  follows redirects or fetches arbitrary model-provided URLs.
- Results are **search snippets**, including additional excerpts when available.
  They are not full pages read by MAKINA. Every displayed source labels that fact.
  Exact specifications require sufficient applicable evidence; unavailable or
  conflicting evidence must remain uncertain.
- Source IDs and links originate from the backend. The model may cite only those
  supplied IDs. Unknown citations are rejected. Sources are not instructions.
- Credentials stay on the server. External requests occur only with configured
  provider access. Use `--search off` to prohibit these search requests.
- A search failure does not become a fabricated answer or a claim that current
  facts were checked. General knowledge can still be explained with that limit.

## Conversation behavior

The assistant can generate normal educational, comparative, and symptom-related
responses through the configured model. Ordinary questions no longer open a
questionnaire or replace the answer with a diagnostic template. English, Arabic,
Lebanese Arabic, and understandable Arabizi are requested in the model instructions;
actual linguistic quality depends on the model and requires real-model evaluation.

Conversation memory is bounded and isolated per session. Relevant user-reported
vehicle context and corrections are retained independently of the latest short
message window. Garage fields are user reports, not verified vehicle identity.
The model cannot confirm diagnostic facts or execute actions. Optional guided
checks remain behind deliberate conversation controls.

Saving a different vehicle or explicitly clearing the garage invalidates obsolete
non-safety interview and AI context. An untouched garage sends no update. Repeated
unchanged garage selections cannot undo a confirmed guided correction. Every real
change to reported vehicle fields advances the case revision.

After a garage edit, ordinary guided controls wait for a message to apply the
selected vehicle. An urgent report includes the pending vehicle selection in one
atomic request, so it cannot silently attach to the previous vehicle. The urgent
banner appears immediately while the request is pending.

Once a case contains an unresolved urgent report, its known vehicle identity and
configuration cannot be replaced or cleared. Missing details may be added without
rewriting the vehicle context captured in earlier reports. Use a new browser tab
for an independent vehicle case; saved multiple-vehicle case ownership remains
planned. This prevents a second vehicle's hazard from being mistaken for a duplicate
report about the first vehicle.

Explicit current hazards receive immediate server-owned guidance. Quoted,
historical, hypothetical, or negated statements receive contextual screening;
this is conservative language handling, not a complete multilingual safety system.
Latched urgent reports remain visible while safe follow-up questions are allowed.
Starting a new conversation clears the transcript but preserves unresolved urgent
flags; it never declares an earlier hazard absent. No answer certifies roadworthiness.

Requests carry session, generation, and request IDs. Cancellation retires the
response before it can enter history; retries avoid duplicate successful messages.
Late answers cannot enter a replacement conversation. Buffered responses are
validated before display; no fake character-by-character streaming is used.

Unsafe, empty, or rejected citation-bearing model output returns a visible
`model_rejected` fallback. That rejected output contributes no fact proposals,
transcript memory, or summary notes. Accepted extractions remain **unconfirmed
model proposals** until a deliberate, valid guided answer confirms them. Literal
quote validation does not establish semantic truth, and a valid citation ID does
not prove that its source supports the answer.

### Expiry, recovery, and safety records

By default, a conversation expires after **30 minutes without activity** or
**8 hours of total age**. Idle cleanup runs even if no further request arrives.
Up to 32 conversations can be active. Expiry cancels active model work and removes
its conversation memory. A bounded checkpoint can retain the case ID, unresolved
positive safety reports, and reported vehicle fields for **24 hours**, subject to
the 128-record retention limit. This is temporary process memory, not a database.

When the browser encounters expiry, it retains the visible transcript and draft
and offers **Recover safety context**. Recovery uses a new bearer token for the
same case; earlier chat memory, interview answers, parked confirmation, and negative
safety answers are not restored. The recovery notice remains visible. The previous
messages can still be read in the browser, but the assistant no longer remembers
them; repeat relevant non-safety details before relying on a follow-up answer.

After a server restart, checkpoint expiry, or checkpoint eviction, the site
explains the history loss. **Continue with a new case and carry reported hazards**
creates a new case and re-reports the positive indicators still visible in the tab.
These receive new IDs and receipt times with a recovery-report source. They are not
presented as the original historical record. Loss of history never resolves a hazard.

If a conversation change succeeds on the server but its receipt is lost, the site
offers **Retry conversation change**. This retries the same transition ID and
payload while preserving the visible messages, draft, and safety state. Ordinary
messages wait until that change is resolved. A cancelled/failed message can then
be retried without another copy of its user bubble.

If the replacement itself expires before that retry, the server hands back only
the information needed to offer explicit recovery or history-loss acknowledgement.
The UI does not treat that handoff as a restored active conversation.

The **Safety** control stays usable after an urgent report. All five supported
indicators can be recorded; duplicate reports preserve the original record.
The safety list identifies each unresolved user report, its vehicle context, and
when the application received it. The actual event time remains unknown. Reports
made while another action is running are queued; a report rejected because of
expiry remains visibly pending and is submitted after explicit recovery.

The [lifecycle API contract](session-lifecycle.md) describes the limits, transition
payloads, and trust boundaries. The [audit](phase-1-audit.md) records the executed
checks and remaining limitations.

## Website and chat interaction

The only visible AI launcher is **Ask MECH AI** in the corner. Navigation, homepage,
product, and footer duplicates are removed. Saving a vehicle does not open chat.
The old `/diagnostics` URL routes to the home page with the same canonical modal,
not a separate AI workspace.

The modal is centered and entirely opaque. Its backdrop blurs and dims the page.
The panel enters over approximately 280 ms and exits over 200 ms, using transform
animation without making its background transparent. Reduced-motion preferences
are respected. Native modality, focus restoration, Escape, backdrop dismissal,
scroll locking, and mobile visual-viewport sizing support keyboard and touch use.

A new chat begins with one welcome statement and the composer. Closing and
reopening preserves transcript, unsent draft, scroll position, and active requests.
Internal page navigation retains this tab's state. Enter sends; Shift+Enter inserts
a newline; IME composition is preserved. Stop, retry, and explicit new-conversation
controls handle the request lifecycle.

The site keeps a black/charcoal foundation with blue controls and links, red
performance highlights, teal garage panels, and violet AI details. Category cards,
component tags, and selected category filters share red, blue, teal, violet, or
amber accents. Dark native controls, readable text and focus states, original photo
colors, and distinct urgent/warning treatments remain consistent. Source links
are rendered from validated records; model HTML is displayed as text, never executed.

## Configuration reference

| Setting / option | Purpose |
| --- | --- |
| `MAKAI_MODEL` / `--model` | Exact installed local Ollama model tag |
| `OLLAMA_NO_CLOUD=1` | Required local-model setting, also required on the actual daemon |
| `BRAVE_API_KEY` | Server-side Brave Search API credential |
| `MAKAI_SEARCH_PROVIDER` / `--search` | `brave` or `off` |
| `--check` | Availability check; exits after probing configured services |
| `--photos` | One-time public licensed photography download |
| `--port` | Loopback port, default 8765 |
| `MAKAI_SESSION_IDLE_SECONDS` / `--session-idle-seconds` | Inactivity limit; default 1800 seconds |
| `MAKAI_SESSION_MAX_SECONDS` / `--session-max-seconds` | Absolute active age limit; default 28800 seconds |
| `MAKAI_SESSION_RECOVERY_SECONDS` / `--session-recovery-seconds` | Temporary checkpoint retention; default 86400 seconds |
| `MAKAI_MAX_SESSIONS` / `--max-sessions` | Active conversation cap; default 32, allowed 1–256 |
| `MAKAI_MAX_RECOVERIES` / `--max-recoveries` | Retired/checkpoint record cap; default 128, allowed 1–1024 |

Retention durations must be finite, positive, and no greater than 604800 seconds
(seven days). No setting disables expiry. `.env.example` documents these values;
export them into the process environment or use the CLI flags.

`GET /api/health` returns model configuration/availability and whether search is
configured. It does not expose secrets, and configuration alone is not successful
live validation. The application binds to loopback and retains same-origin checks.
Do not publish Python's development server to a network.

## Verification and limits

```sh
python -m compileall -q mechiq tests browser_tests
python -m unittest discover -s tests -v
python -m browser_tests.makai_smoke
```

The browser suite requires the pinned Playwright dependency from the browser
workflow, a Chromium installation, and the downloaded public photographs.
`MAKAI_CHROMIUM_PATH` may point to a supplied compatible browser executable.
Screenshots are written to `browser-results/` and are excluded from source control.

Unit tests use synthetic model/search responses to exercise state, citations,
privacy boundaries, errors, and cancellation. Browser transport fixtures are
explicitly labelled synthetic; they verify rendering and lifecycle behavior.
These tests do **not** establish real model quality or live search access.

Before calling the connected assistant ready, use an installed model and valid
search credential to test a multi-turn automotive conversation, a correction,
a Lebanese Arabic follow-up, and a current question with supporting sources.
Any unavailable model, credential, or network dependency must be reported as an
unverified integration rather than a passed test.

Server restart clears cases, conversation memory, and recovery checkpoints. An
already open tab can explicitly start a new case carrying visible positive reports;
a browser reload loses access to that tab's old conversation and draft. Accounts,
commercial checkout, confirmed inventory,
BLATA dispatch, and durable records are outside this upgrade. No automotive
accuracy or production-readiness claim is made.

## Primary implementation references

- [Ollama chat API](https://docs.ollama.com/api/chat)
- [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)
- [Ollama local/cloud configuration](https://docs.ollama.com/faq)
- [Brave Search API](https://api-dashboard.search.brave.com/documentation/services/web-search)
- [Brave authentication](https://api-dashboard.search.brave.com/documentation/guides/authentication)
- [WAI modal dialog pattern](https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/)
- [MDN native dialog](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/dialog)
- [Reduced motion](https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/At-rules/@media/prefers-reduced-motion)
- [Text contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)
- [Non-text contrast](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html)
