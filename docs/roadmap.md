# MAKINA / MechIQ implementation roadmap

Updated: **14 December 2026**. The [Phase 1 audit](phase-1-audit.md) records the verified starting revision and distinguishes reproduced defects from limitations.

The objective is an explainable automotive assistant with deterministic safety, attributed evidence, useful diagnostic questions, and reproducible evaluation. Work proceeds in focused, reviewable phases. Dependencies and optional integrations must never be described as completed because a mock or UI demonstration works.

## Status and completion rules

| Phase | Status | Current boundary |
| --- | --- | --- |
| 1. Foundation and reliability | **Implemented and verified within the local-preview scope** | 246 tests, including 80 added regressions; nine candidate GitHub checks passed; actual Chromium behavior and representative screenshots inspected. |
| 2. Advanced AI architecture | Planned; some provider and conversation foundations already exist | Model-independent work can proceed without Ollama. Live evaluation is blocked until a model is available. |
| 3. Diagnostic intelligence | Planned; independent core libraries already exist | Current guided interview offers broad inspection areas; unified evidence-linked reasoning is not implemented. |
| 4. Professional full-stack architecture | Planned | No durable database, migrations, user accounts, or multi-user authorization is claimed. |
| 5. Automotive services | Planned | Catalog and roadside-related UI are demonstrations, not verified commerce or dispatch. |
| 6. Professional release | Planned | No public deployment or production-readiness claim. |

Every phase needs a focused implementation, regression tests, a review of relevant security boundaries, verified documentation, and an explicit list of remaining limits. Record commands, runtime, tested revision, failed/skipped checks, and the distinction between deterministic tests, synthetic provider tests, actual-model results, and qualified automotive validation. Preserve meaningful existing tests.

## Phase 1 — Foundation and reliability

**Objective:** repair lifecycle, safety preservation, and model-output integrity before expanding the product.

### Deliverables

- Verified repository audit and baseline; preserve working Windows/Ubuntu CI and the existing browser workflow.
- Configurable server-owned idle and absolute expiry, cleanup, bounded active cases and recovery checkpoints, cancellation, stale-generation protection, and duplicate-request handling.
- Explicit recovery when a checkpoint exists, and explicit acknowledgement when restart or retention limits made earlier history unavailable. Lost transition responses use an explicit successor handoff if the replacement has itself expired or disappeared; retry never silently restores history.
- An immutable case-scoped hazard ledger preserving all distinct flags, original receipt time, intake provenance, and known reported vehicle context across conversation rotations and retained checkpoints.
- Rejection of unsafe or invalid model contributions before they can affect proposals, notes, or memory; conservative extraction validation, corrected vehicle context, and explicit garage clearing when no urgent report exists.
- One vehicle per urgent case: protect known identity/configuration from replacement or clearing, permit compatible additions of unknown details without rewriting historical provenance, and keep independent vehicles in separate cases.
- Small modules for lifecycle policy, safety records, conversational context, and browser transport/recovery, with regression coverage.

### Acceptance criteria

1. The complete baseline suite remains passing, new regressions pass, and the final Python/JavaScript syntax checks are recorded against the final tree.
2. Controlled-clock tests prove both expiry types and resource bounds. Expired, reset, retired, and shutdown operations cannot commit late results. Old-generation actions are rejected while current-generation urgent reports still take priority over stale ordinary revisions.
3. All five distinct hazards survive sequential, concurrent, compound-text, repeated, and full-history scenarios. Duplicate requests do not create duplicate safety events or rewrite first-report provenance.
4. Recovery preserves the retained case/vehicle association and original safety records. Unavailable history is visibly acknowledged; a fresh report never impersonates a historical record. An exact transition retry with an expired/missing successor offers an explicit handoff rather than automatic restoration. Expiry and reset never imply a resolved hazard.
5. Unsafe, empty, structurally invalid, and unsupported attempted-search fallbacks retain no rejected model facts or memory. Cancellation removes surviving compacted contributions. Guided corrections invalidate obsolete projected vehicle fields, and an unchanged garage draft cannot undo them. Explicit non-urgent clearing also removes stale prompt context; every actual vehicle-context change advances the revision.
6. Known identity/configuration changes or clears on an urgent case return `409 vehicle_context_locked` without modifying the ledger. Compatible unknown fields can be added without backfilling earlier report provenance. Stale hazard drafts observe the same rule. A separate fresh tab creates an independent case for another vehicle; new conversation retains the existing unresolved case.
7. Actual browser checks verify recovery/handoff controls, explicit clearing, urgent vehicle restrictions, and repeated hazard reporting, including keyboard and mobile interactions. Screenshots support visual claims. Missing browser dependencies are reported as a blocked gate.
8. The security/diff review confirms server enforcement, finite retention, no credentials, and no unrelated files. The documented limits still state that the preview has no durable records or user accounts.

**Current verification:** the complete local suite passes 246 tests on Python 3.12.16. Python compilation, both JavaScript syntax checks, whitespace checks, independent vehicle-integrity review, all four hosted Python matrix jobs, actual Chromium acceptance, and CodeQL checks passed. The browser generated 47 screenshots; representative desktop/mobile/tablet views were inspected. The [audit](phase-1-audit.md#phase-1-verification-gates) identifies the implementation commit, CI runs, evidence, and remaining limits.

**Completion gate satisfied for the recorded implementation candidate.** Recheck any subsequent PR head before merge. Ollama and paid API credentials were not prerequisites for these deterministic fixes; their absence continues to block real-model and live-search evaluation.

## Phase 2 — Advanced AI architecture

**Objective:** improve conversational usefulness while keeping untrusted generation subordinate to application rules.

### Deliverables

- A provider-independent interface retaining local Ollama compatibility and deterministic mock providers, with availability checks, deadlines, cancellation, context limits, concurrency limits, and clear failure states.
- Consistent request/response contracts, memory provenance, explicit correction behavior, and safe context selection for English, Arabic, Lebanese Arabic, and Arabizi.
- Claim-level source attribution with source excerpts where permitted, retrieval time, source quality indicators, vehicle/market applicability, conflicts, and abstention.
- Versioned evaluations and machine-readable results. Separate offline behavior, synthetic outputs, real model answers, and human-reviewed findings.
- A documented setup path based on the user's actual RAM, CPU, GPU, and storage when a real local model becomes available; exact PowerShell instructions and explicit model download choices.

### Acceptance criteria

1. All provider implementations pass the same contract tests for valid output, malformed output, unavailable service, timeout, cancellation, bounded context, and duplicate requests. Mock tests are visibly labeled and require no paid credentials.
2. The model cannot directly authorize state changes, set a hazard absent, create verified findings, execute network requests, or control a vehicle. Hosted providers require explicit configuration and a documented privacy boundary.
3. Every displayed source reference resolves to a backend-supplied record. Evaluation includes a valid but irrelevant citation, unsupported specifications, contradictory sources, stale data, and wrong-market/wrong-vehicle evidence; inadequate support produces uncertainty or abstention.
4. A curated initial evaluation cohort has unique case IDs, expected behavior, provenance, language, and failure category. New cases add meaningful distinctions; repeated templates do not inflate coverage.
5. Real-model quality, hallucination, context retention, latency, and resource use are reported only after execution against a named model/configuration and documented hardware. Availability checks alone do not satisfy this gate.

**Current blocker:** real model execution and live search are unavailable in the audit environment. This blocks their evaluation, not implementation of contracts, mocks, retrieval validation, or test infrastructure. Semantic claim support and multilingual quality remain unverified until independently evaluated.

### Evaluation growth target

The requested **500-case target is planned**, not an existing dataset or a result. Build and review smaller useful cohorts first, then expand toward:

| Category | Target cases |
| --- | ---: |
| Automotive knowledge | 100 |
| Diagnostic reasoning | 100 |
| Urgent safety scenarios | 100 |
| Memory and corrections | 50 |
| Arabic, Lebanese Arabic, and Arabizi | 50 |
| Citation support and hallucination | 50 |
| Adversarial and malformed input | 50 |
| Total | **500** |

Measure dangerous reassurance, unsupported claims, abstention, correction accuracy, source applicability, and failure recovery separately. Do not combine synthetic software pass rates with real-world diagnostic accuracy.

## Phase 3 — Diagnostic intelligence

**Objective:** connect the existing core libraries into one transparent starting-system investigation before expanding system coverage.

### Deliverables

- One diagnostic application service connecting vehicle context, symptoms, deterministic safety, validated evidence, missing/contradictory observations, hypotheses, question selection, revision, and an advisory report.
- An initial sourced rule/question catalog for conventional starting concerns. Record each rule's applicability, supporting references, limitations, and review status.
- Runtime integration of `hypothesis.py`, `question_planning.py`, `evidence_conflicts.py`, `evidence_codec.py`, and the DTC parsing/batch/evidence modules with the existing interview/session projection.
- Versioned JSON and CSV imports of existing read-only reports, with size limits, timestamps, units, code statuses where supplied, provenance, duplicate detection, validation, preview, explicit confirmation, and atomic commit.
- A dedicated diagnostic workspace showing selected vehicle, safety timeline, evidence, imported codes, unverified hypotheses, supporting/contradictory observations, missing information, and safe next questions. Natural chat remains available separately.
- An exportable advisory report that distinguishes user reports, imported measurements, retrieved references, unverified hypotheses, contradictions, unknowns, and independently verified findings.

### Acceptance criteria

1. End-to-end tests demonstrate that corrected/invalidated observations revise or remove dependent hypotheses and question rankings. Unknowns do not eliminate candidates or become absent findings.
2. Every hypothesis references usable observations and applicable source-backed rules. No calibrated probability or confirmed failed component is fabricated; a DTC alone never proves a replacement is needed.
3. Question selection uses the real integrated candidate model, respects previously answered questions, handles unmapped answers and contradictions, and cannot bypass urgent triage or request hazardous live tests.
4. Import tests cover malformed data, unsupported versions, duplicate records, mixed units, unknown timestamps, conflicting records, vehicle mismatch, size limits, failed confirmation, and rollback without partial evidence.
5. Replay and exported reports preserve evidence identity/provenance and clearly show uncertainty. Receipt time never substitutes for an unknown measurement or occurrence time.
6. The actual workspace is inspected in a browser; all important information is keyboard accessible and clearly identified as advisory. Qualified review is recorded before claiming automotive validity.

**Expansion gate:** extend from the evaluated starting workflow to charging, performance, cooling, braking, steering, suspension, transmission, electrical concerns, noises, and vibrations only as source coverage and validated cases justify it. Do not implement ECU writes, code clearing, actuator commands, calibrations, or unvalidated live hardware control.

## Phase 4 — Professional full-stack architecture

**Objective:** add durable ownership and reliable multi-user infrastructure without obscuring the deterministic engine.

### Deliverables

- A documented API/service/repository boundary and a measured decision on FastAPI/Pydantic, SQLAlchemy/Alembic, SQLite for local storage, and PostgreSQL for hosted concurrency when justified.
- A reviewed schema for users, vehicles, cases, attributed observations, unresolved safety events, source records, imports, and request identities; transactional updates and migration history.
- Authentication, authorization, secure sessions, data retention/deletion controls, saved multiple vehicles with explicit case switching and garage ownership, and database-level integrity constraints. Replace Phase 1's fresh-tab separation only after the durable association and access rules are tested.
- A production ASGI path, health/readiness endpoints, structured privacy-conscious logs, graceful shutdown, configuration validation, backup/restore procedures, and container setup where useful.

### Acceptance criteria

1. ADRs state why each chosen dependency is needed. The application remains a modular monolith; frameworks and a React/TypeScript migration require concrete benefits rather than portfolio appearance.
2. Migration, rollback/recovery, transaction, uniqueness, and foreign-key tests pass against the supported databases. A documented backup is restored and checked for integrity.
3. Authorization tests prove one user cannot read or modify another user's vehicles, cases, evidence, source records, or exports. Client-supplied identifiers and model output cannot grant access.
4. Concurrent mutations, retries, expiry, and restart recovery preserve safety records and request semantics. Retention policies identify what is retained, for how long, and how the user can manage it.
5. Deployment tests cover resource limits, readiness failures, secret handling, dependency checks, and shutdown. No database or production-readiness claim is made until these implementations exist and pass their gates.

## Phase 5 — Automotive services

**Objective:** expand useful product demonstrations after the core reasoning and ownership model are credible.

### Deliverables

- BLATA roadside-assistance demonstration with explicit simulated status, consent-aware location handling, understandable request states, and failure/cancellation behavior.
- Component discovery with verified reference data where available, explicit fitment uncertainty, and a clearly simulated cart/order flow.
- A consistent black/graphite/orange design system, responsive pages, accessible forms, clear empty/error/loading states, Arabic right-to-left support, and the single primary **Ask MECH AI** launcher.

### Acceptance criteria

1. A user can distinguish a simulation from an actual supplier, charge, order, or dispatch at every consequential step. No fake inventory, prices, ratings, delivery estimates, or vehicle compatibility is represented as verified.
2. Real purchasing stays disabled until legitimate suppliers, validated fitment, secure payment handling, and relevant operating policies are established. Real dispatch requires a separately authorized, tested service integration.
3. Desktop, tablet, and mobile browser checks cover keyboard navigation, focus, labels, contrast, touch targets, reduced motion, RTL content, and meaningful validation. Actual screenshots accompany visual completion claims.
4. Image/reference rights and attribution are reviewed; product research informs general usability without copying distinctive branding or proprietary assets.

## Phase 6 — Professional release

**Objective:** publish an honest, reproducible portfolio demonstration with evidence for its claims.

### Deliverables

- End-to-end verification, security review, deterministic and mock-provider evaluations, actual model evaluation when available, and documented qualified automotive review where relevant.
- Deployment/runbooks, tested backup and recovery, installation and troubleshooting instructions, architecture/API/database documentation, release notes, actual screenshots, and a reproducible demonstration script or recording.
- A measured report listing model/configuration, hardware, evaluation dataset version, latency/resource observations, failure categories, and unresolved limitations.

### Acceptance criteria

1. All release-required checks pass on the exact release candidate; failures and skipped/blocked integrations are explicit. Earlier `main` or pull-request results cannot stand in for the candidate's results.
2. There are no unresolved release-blocking findings from authorization, input/output handling, session integrity, dependency, privacy, or recovery reviews. Security assertions describe tested boundaries rather than absolute guarantees.
3. Software ownership, contributor rights, image/reference licenses, and any proposed software license have maintainer approval. No license is invented from repository visibility alone.
4. A recruiter demonstration initially uses synthetic cases and controlled educational functionality. It makes no certified-diagnosis, roadworthiness, commercial availability, or production-readiness claim beyond verified evidence.
5. Public deployment, releases, merge to `main`, destructive operations, and paid infrastructure require the user's explicit authorization. Prepare a concrete reviewable candidate and its verification record before requesting any final approval.

Live evaluation remains blocked until the required model and authorized services exist. Qualified automotive validation remains a separate gate even after software and model tests pass.
