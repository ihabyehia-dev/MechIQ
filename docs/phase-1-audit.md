# Phase 1 audit and engineering decisions

Audit date: **14 December 2026**.

Baseline: [`f2664427659894156199eb4d1af275bb3a7a25b0`](https://github.com/ihabyehia-dev/MechIQ/commit/f2664427659894156199eb4d1af275bb3a7a25b0), verified as both the latest remote `main` and the local starting revision. The earlier audit named the same revision; its reported results were not treated as a new verification run.

**Status: Phase 1 changes pass local verification; the modified browser and hosted CI gates remain pending.** This document separates baseline findings, the implementation, and remaining release gates. Passing tests on the earlier `main` does not validate the modified working tree. See the [six-phase roadmap](roadmap.md) for later work.

## Verified baseline

| Check | Recorded result | Scope and limit |
| --- | --- | --- |
| Local Python runtime | Python 3.12.16 | This was the execution environment, not a compatibility claim for every Python version. |
| `python -m unittest discover -s tests -v` | **166 tests passed in 1.389 seconds** before implementation | Deterministic software tests and synthetic provider fixtures; the elapsed time is one test run, not a model or application performance benchmark. |
| Python `compileall` | Passed | Syntax/import compilation does not establish runtime correctness. |
| JavaScript syntax check | Passed with Node | This is not rendered-browser or accessibility verification. |
| GitHub checks for the exact baseline commit | **8 successful checks:** four Python/OS matrix jobs, one browser job, and three CodeQL checks | Verified on the current commit, not copied from an older pull-request summary. This does not establish automotive validity. |
| Local rendered-browser rerun | Blocked at baseline: Chromium executable unavailable | The hosted browser job passed for baseline `main`; the modified UI still requires its own verification. |
| Local model | Ollama executable unavailable; `MAKAI_MODEL` unset | No live model conversation, quality, latency, or hardware measurement was performed. |
| Live web search | `BRAVE_API_KEY` unset | No live Brave integration was claimed. Synthetic search fixtures exercise software behavior only. |

The checked-in workflows are [Python verification](../.github/workflows/ci.yml) and [browser verification](../.github/workflows/browser.yml). The Python matrix covers Python 3.12/3.13 on Ubuntu and Windows. Both workflows use read-only repository permissions. The browser workflow installs its pinned Playwright dependency, installs Chromium, obtains credited public photographs, and runs the browser smoke suite. Three CodeQL checks were observed in GitHub's results; there is no checked-in CodeQL workflow file in this baseline.

The audit read the repository documentation, contribution and security policies, backend and browser implementation, provider and retrieval boundaries, diagnostic modules, tests, and workflow files. The findings below use source inspection and synthetic in-memory or loopback reproductions. They are not results from vehicle operation, paid services, or real-model evaluation.

## Verified defects

Priorities describe the order of engineering work in this local prototype. They are not calibrated automotive risk scores. API, engine, and provider results below were reproduced at the baseline revision with synthetic calls before editing. Browser loss paths were established from source inspection and corresponding server-state transitions; this was not a local rendered-browser run.

| ID / priority | Observed behavior | Cause and Phase 1 response |
| --- | --- | --- |
| F1 / P0 | Two distinct explicit hazard reports retained only the first; five concurrent reports also retained only one. An offline chat brake-loss report followed by smoke retained only brake loss. | `CaseStore.action()` returned immediately once urgent; chat also skipped recording after urgency. Accumulate every distinct flag under the case lock, including compound messages. |
| F2 / P0 | One message describing all five recognized hazards produced only its first recognized flag. The browser disabled additional hazard reports after urgency and discarded queued reports once urgent. | Return all contextual flags; keep the compatibility helper for existing callers. Allow additional reports and retain a queue of distinct pending flags in the browser. |
| F3 / P0 | After 127 ordinary events and one urgent report, the interview rejected a second distinct hazard. Repeating a direct positive report appended another event. | Separate the ordinary-event budget from the five distinct urgent-report slots; make repeated positive reports idempotent. |
| F4 / P0 | Rejected unsafe or empty model replies could leave fact proposals in the response and next conversation context. An uncited attempted-search fallback had the same problem. | A display replacement is insufficient. Reject the model contribution as a unit: reply, proposals, notes, and context updates must share one acceptance decision. |
| F5 / P0 | After a server restart, the browser's missing-session fallback could turn a previously displayed urgent case into a fresh non-urgent case without a history-loss warning. | Replace silent fallback with explicit recovery or acknowledged history loss. Re-reported positive indicators are new user reports, not reconstructed historical records. |
| F6 / P1 | Creating 32 cases filled capacity; the 33rd was rejected with a restart instruction. No automatic expiry reclaimed abandoned cases. | Add bounded server-side idle and absolute expiry, regular cleanup, and a separately bounded recovery checkpoint store. |
| F7 / P1 | After enough distinct chat requests evicted the response cache, reusing the first request ID created another turn. | Keep duplicate-request retirement bounded and explicit; an evicted response must not silently make an earlier completed request new again. |
| F8 / P1 | A blocked cancellable mock remained active after `server_close()` and could later commit history. Controlled reset interleavings also let old-generation work affect the new generation. | Cancel registered work on expiry, retirement, reset, and shutdown. Check session/generation identity at admission and commit under coordinated locks. |
| F9 / P1 | Extraction accepted `powertrain=battery_electric` from the unrelated quote `My car`, and accepted `cranking=yes` although `yes` is not a valid option. | Reuse deterministic field validation, require conservative literal support, reject ambiguous duplicate keys, and label accepted extraction as a model proposal until explicitly confirmed. Literal support still does not prove meaning. |
| F10 / P1 | Changing the reported garage vehicle left old mileage, symptoms, notes, and earlier transcript context in the next model prompt. Cancelling a turn after compaction also left its extracted vehicle fact and note. | Isolate active vehicle context, invalidate obsolete context after corrections, and retain originating request IDs on compacted contributions so cancellation can remove them. |

Controls that already worked were retained: malformed structured model output returned no proposals or history; an extra model action field was rejected; model proposals did not directly modify interview answers; separately created cases had separate context; existing urgent flags resisted negative safety updates and ordinary corrections. Tests must preserve these behaviors while fixing the defects above.

### Findings from independent integration review

The following four defects were reproduced while reviewing the first combined Phase 1 implementation. They are follow-up integration findings, separate from the frozen baseline results above. All four were fixed, covered by regressions, and independently rechecked through synthetic `CaseStore`/`ChatService` calls. Browser verification remains a separate gate.

| ID / priority | Reproduced behavior | Selected correction |
| --- | --- | --- |
| R1 / P1 | Correcting a confirmed vehicle make removed downstream interview answers but restored the old model, year, engine, and configuration through the cached `reported_vehicle` projection. The next provider prompt combined the new make with obsolete fields. | Invalidate projected vehicle fields with the active interview branch. An unchanged browser garage selection must not overwrite a newer guided correction or restore discarded fields. |
| R2 / P1 | Sending an explicit empty garage selection left the earlier vehicle, notes, and transcript in the next prompt. | Distinguish an omitted selection from an explicit clear. When no urgent report exists, clearing the selection removes obsolete case and conversation context, including when the generated reply is rejected. |
| R3 / P0 | Rebinding an urgent case from vehicle A to B and reporting the same flag for B retained only A's first report: case/flag deduplication hid the second vehicle's report. | Keep one vehicle per urgent case. Reject replacement or clearing of known identity/configuration fields with `409 vehicle_context_locked`; a different vehicle needs an independent case. Apply this restriction to stale-revision hazard reports as well. |
| R4 / P1 | Adding a previously unknown vehicle field changed the snapshot without incrementing its revision. An exact retry of an older request then returned an obsolete vehicle snapshot with the same revision. | Every actual stored vehicle-context change advances the revision. An unchanged selection remains idempotent; cached replies cannot pass stale-state checks after context changes. |

### Limitations and proposed features

These are different from the reproduced defects:

| Area | Classification | Current boundary |
| --- | --- | --- |
| Citation support | Verified architectural limitation | A real source ID could accompany an invented exact specification that its snippet did not support. ID binding proves the reference exists, not that it supports the claim. Claim-level support, applicability, and conflict handling belong to Phase 2. |
| Language screening | Known limitation | Deterministic text patterns cover selected current-report expressions. They are not a complete multilingual hazard classifier or prompt-injection defense. |
| Vehicle identity and access | Architectural limitation | User-entered vehicle fields and random local case capabilities are not verified vehicle identity, user accounts, or multi-user authorization. |
| Durability | Deliberate Phase 1 boundary | Cases, recovery checkpoints, and chat context remain process memory. Restart recovery cannot restore records that were never persisted. |
| Diagnostic intelligence | Existing components awaiting integration | Hypothesis contracts, question ranking, DTC intake, and conflict detection exist but are not a unified user-facing diagnostic pipeline. |
| Automotive correctness | Unverified | Synthetic software tests cannot establish safe-driving decisions, repair accuracy, manufacturer coverage, or real-world diagnostic quality. |
| Hosted operation and services | Proposed later features | Production ASGI serving, database migrations, accounts, commercial checkout, live dispatch, and verified supplier fitment are not implemented by this phase. |

## Existing diagnostic path

The optional guided interview is connected to the UI. Casual chat is a separate path and does not have to become a questionnaire.

| Component | Runtime connection at baseline | Consequence |
| --- | --- | --- |
| `makai_assets/app.js`, `makai_web.py`, `makai_api.py` | Browser actions call local routes and `CaseStore`. | A working website demonstrates transport and UI, not a connected model or complete diagnostic engine. |
| `interview_session.py`, `interview.py`, `safety.py` | `CaseStore` replays answers and requests the next deterministic step; safety interrupts the interview. | Starting, noise, and drivability branches offer broad inspection areas, not ranked confirmed failures. |
| `interview_evidence.py`, `evidence.py`, `evidence_collection.py` | Snapshot projection produces attributed observations displayed in the evidence section. | Active answers, unknowns, and invalidated branches remain distinct. Snapshot observation IDs are not permanent event IDs. |
| `hypothesis.py` | Referenced by its tests, not the API/interview. | It validates usable evidence references but does not generate or rank candidates in the application. |
| `question_planning.py` | Independent ranking library and tests. | No integrated, sourced candidate/question catalog currently calls it. [Its guide](next-question-planning.md) states this explicitly. |
| `evidence_conflicts.py` | Independent comparison library and tests. | It compares suitable scalar reports at known matching observation times/units. A report receipt timestamp cannot substitute for a vehicle observation time. |
| `evidence_codec.py` | Independent strict observation serialization and tests. | No versioned scan-import or advisory-export application flow is connected. |
| `dtc.py`, `dtc_batch.py`, `dtc_evidence.py` | Independent parsing, atomic intake, and projection libraries with tests. | Codes are syntax-validated observations. There is no upload route, code-status workflow, or component-failure inference. |

Phase 3 will connect these through one diagnostic application service, starting with a sourced, applicability-aware starting-system workflow. Broadly rewriting these already tested contracts is unnecessary for the reliability fixes.

## Selected Phase 1 architecture

Keep a **modular monolith using the Python standard library**, existing deterministic engine, and modular browser JavaScript. This limits the size of the first change and lets lifecycle and output-integrity fixes be verified against existing behavior. Introduce small modules where they own a clear rule: `session_lifecycle.py` for policy, `case_safety.py` for the immutable hazard ledger, `mech_context.py` for attributed conversation context, and `case-client.js` for browser transport/recovery. The implementation remains a loopback research preview.

### Session policy and recovery

The agreed defaults are explicit product choices for this preview, not values certified by a standard:

| Policy | Default | Purpose |
| --- | --- | --- |
| Idle lifetime | 1,800 seconds / 30 minutes | Reclaim inactive cases. |
| Absolute lifetime | 28,800 seconds / 8 hours | Bound a conversation even when activity continues. |
| Active capacity | 32 cases | Bound live case and conversation resources. |
| Recovery retention | 86,400 seconds / 24 hours | Retain a minimal expired-case checkpoint within the same process. |
| Recovery capacity | 128 checkpoints | Bound retained expired-case metadata; oldest checkpoints can be evicted. |

`SessionPolicy` validates finite positive retention settings, with a seven-day upper bound, and bounded capacities. Expiry uses elapsed-time accounting; safety receipt timestamps use aware UTC datetimes. Automatic cleanup must run during server operation even without another case mutation. Retired operations are cancelled and late commits rejected.

An expiry checkpoint contains only case identity, unresolved safety reports, reported vehicle context, and retention metadata. **It contains no chat transcript or earlier diagnostic answers.** Recovery rotates the session capability and starts fresh intake while retaining the original safety ledger and known vehicle context. It does not resolve a hazard.

After restart or checkpoint eviction, recovery must say that history is unavailable and require explicit acknowledgement. Positive indicators still displayed by the browser may be reported again with new server receipt times and `recovery_report` provenance. Client state cannot recreate an authoritative old timestamp, assert absent hazards, or submit a trusted transcript. No database or persistent user data is introduced by default.

Conversation transitions use bounded retry associations. If a replacement or recovery response was lost, an identical transition retry can return its still-active successor. If that successor has since expired or become unavailable, the retry supplies an explicit recovery handoff for that successor. The browser must present recovery or history-loss acknowledgement; the retry does not automatically restore an expired case, recreate missing history, or reactivate the original retired token. Transition fingerprints and generation checks remain part of that boundary. The [session lifecycle guide](session-lifecycle.md) describes the operational flow.

### Vehicle context within a case

Explicit garage selection and guided interview answers are both user reports, with distinct update semantics. Repeating the same garage selection must not undo a later guided correction. A correction invalidates dependent vehicle information along with the interview branch; obsolete values cannot return through a cached projection. Every actual stored context change increments the case revision so retries and concurrent responses can detect outdated snapshots.

For a case without an urgent report, an explicit empty garage selection clears the selected vehicle and obsolete diagnostic/conversation context. An omitted selection does not mean clear. This is a user context change independent of whether the subsequent model reply is accepted.

Once a case is urgent, known vehicle identity and configuration cannot be replaced or cleared. The server returns `409 vehicle_context_locked` and preserves the existing vehicle and safety ledger. Previously unknown fields may be added when supplied known fields agree with the case, but this later information never backfills or relabels an earlier hazard's captured vehicle context. A model-proposed correction cannot override the restriction, and a conflicting stale browser draft cannot attach another vehicle's hazard to the case.

Phase 1 uses a fresh independent browser tab to start a case for a different vehicle. The normal new-conversation control rotates the transcript within the existing case and preserves unresolved reports. Saved multiple vehicles, explicit cross-case navigation, and verified ownership belong to the later garage/database phase. These restrictions preserve uncertainty; they do not verify that two reports describe the same physical vehicle.

### Safety ledger and model boundary

Every distinct flag has one stable case-scoped report ID, first server receipt time, server-selected intake channel, and captured reported vehicle context. Duplicate submissions preserve this provenance. `observed_at` remains unknown when the actual occurrence time was not supplied. The public state labels records as user-reported and unresolved. Case rotation or recovery retains the ledger; a model reply cannot edit it.

The interview retains a 128-event ordinary budget plus room for all five distinct urgent reports. Only first positive safety reports use this reserve. Repeated positive reports do not grow history. User-report records are not professional verification, and no workflow certifies a vehicle safe to drive.

Conversation extraction remains subordinate to the deterministic engine. A rejected response cannot retain proposals or compacted memory. Even accepted quoted extraction is an unconfirmed model proposal until the user confirms a valid structured observation. Cancellation and vehicle corrections must invalidate their affected context, including compacted contributions.

### Security and ownership boundaries

Preserve existing same-origin, host, request-size, output-encoding, and content-security controls. Validate case capabilities and generations on the server; browser checks are feedback, not an authorization boundary. Expiry is resource/lifecycle control, not user authentication. Do not expose the development HTTP server publicly.

No repository-level software license was present at the audited baseline. Software ownership, contributor permissions, and asset-specific rights need maintainer review before a license or release claim is added. Existing photograph credits do not establish ownership of all software or future reference data. This phase does not add a license, copy proprietary manuals, or claim parity with a commercial automotive platform.

## Research supporting the decisions

Official sources reviewed on 14 December 2026. The decisions are MechIQ's engineering choices; the sources do not validate this implementation or its automotive accuracy.

| Official source | Decision informed | Limit |
| --- | --- | --- |
| [OWASP Session Management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) | Enforce idle and absolute expiry on the server and document the policy. | Does not supply authentication to this local preview or certify the chosen retention values. |
| [OWASP LLM Prompt Injection Prevention](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html) | Keep authoritative conversation state and control enforcement outside the model; validate inputs and rejected outputs. | Keyword filters have false positives and missed attacks. Structured output and prompts alone do not establish a security boundary. |
| [Python 3.12 `socketserver`](https://docs.python.org/3.12/library/socketserver.html) | Use server lifecycle hooks such as `service_actions()` and explicit shutdown/close handling for cleanup. | Hooks require application-specific cancellation and concurrency tests. |
| [Python 3.12 `http.server`](https://docs.python.org/3.12/library/http.server.html) | Retain loopback-only development serving during Phase 1. | Python documents this server as unsuitable for production. |
| [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs) | Preserve schema-constrained local-provider compatibility and validate returned values. | A schema constrains shape, not the truth or safety of a response; live integration remains untested here. |
| [Bosch ESI[tronic]](https://www.boschaftermarket.com/me/en/equipment/ecu-diagnosis/esitronic/) | Future diagnostic workspace should connect vehicle context, observations, and guided troubleshooting. | Public product description only; no hands-on comparison, borrowed repair content, or comparable-capability claim. |
| [SQLite appropriate uses](https://www.sqlite.org/whentouse.html) | Evaluate SQLite for later local durable storage, with workload and concurrency requirements written down first. | No database is introduced in Phase 1; hosted storage needs its own decision. |
| [FastAPI deployment](https://fastapi.tiangolo.com/deployment/) | Evaluate API validation and ASGI deployment in the full-stack phase. | Framework adoption alone does not provide a secure, monitored production service. |
| [SQLAlchemy overview](https://docs.sqlalchemy.org/en/20/intro.html) | Evaluate a repository/transaction layer and migrations when persistence is implemented. | This is a candidate, not an installed dependency or a completed schema. |

## Phase 1 verification gates

The complete post-change local run passed **246 tests in 1.550 seconds on Python 3.12.16** on 14 December 2026. This includes the original 166 tests and **80 added regressions: 33 lifecycle, 25 response-integrity, and 22 safety tests**. Python compilation for `mechiq`, `tests`, and `browser_tests`, syntax checks for both JavaScript modules, and `git diff --check` also passed. These results describe the verified Phase 1 working tree; candidate CI must be checked on the subsequently published revision. The test duration is not an application or model benchmark.

Independent follow-up calls also confirmed that guided corrections survive unchanged garage drafts, explicit clearing removes obsolete prompt context, additive context changes reject obsolete cached replies, the urgent vehicle lock preserves original provenance, and a lost transition response leading to an expired successor requires explicit recovery.

Phase 1 is not marked complete while the modified browser and hosted checks below remain unverified:

| Gate | Required evidence | Current status |
| --- | --- | --- |
| Full Python verification | `compileall`, complete suite, and the tested tree | Passed locally: 246 tests; compilation passed. Hosted candidate matrix pending. |
| Lifecycle and concurrency | Controlled-clock expiry, capacity, recovery, explicit successor handoff after a lost transition response, generation races, duplicate requests, and cancellation/shutdown tests | Passed in the combined local suite, including 29 new lifecycle regressions. |
| Safety end to end | Sequential/concurrent/compound flags; duplicates; full history; per-case provenance; recovery without clearing; urgent vehicle lock and additive unknown context | Engine/API regressions and independent vehicle checks passed; modified browser verification pending. |
| Response and memory integrity | Unsafe/invalid/uncited rejection, extraction validation, guided corrections versus unchanged garage drafts, explicit clearing, revision integrity, and cancellation after compaction | Passed in the combined local suite using synthetic providers, including 25 new response-integrity regressions. |
| Browser behavior | Actual Chromium rendering, recovery controls, queued hazards, one chat launcher, keyboard/mobile behavior, screenshots where UI changed | Pending; local browser executable absent at baseline |
| Security review | Complete diff, server boundaries, retained data limits, no credential or unrelated artifact changes | Focused boundary review and whitespace check completed; final publication review and candidate CodeQL checks pending. |
| Live model and search | Configured local model and authorized search access; measured execution results | Blocked by unavailable services/configuration; not a Phase 1 software prerequisite |

No test result in this document replaces qualified automotive review. The [diagnostic contract](diagnostic-contract.md) remains the boundary for future reasoning, imports, and advisory output.
