# Local case lifecycle and recovery API

This contract applies to the loopback research preview. Session tokens are bearer
capabilities held in the current browser tab. They are not authenticated user
accounts. All state described here is process memory; restart destroys it. The
HTTP server continues to require the exact local Host and Origin and bounded JSON
requests. Do not expose the development server to a network.

## Ownership and clocks

`CaseStore` owns the canonical case, its immutable `SafetyLedger`, reported vehicle
context, revision, generation, and retention times. `ChatService` owns bounded model
context and request receipts. The browser owns only a draft, visible transcript,
unconfirmed proposals, and pending positive hazard submissions.

A `case_id` is a nonsecret identifier. It remains stable when a transcript is
replaced or an available checkpoint is recovered. The bearer `session` token
rotates for both transitions. `generation` fences obsolete conversation work;
`revision` changes when the current case changes. A new case after unavailable
history has a new case ID and new report identities.

Retention uses a monotonic clock, so wall-clock changes do not alter expiry. Hazard
receipt timestamps use timezone-aware UTC. A receipt timestamp is not the time a
vehicle event occurred. Both clocks are injectable for deterministic tests.

| Policy | Default | Bound |
| --- | ---: | --- |
| Inactivity timeout | 1800 seconds | Positive, finite, at most seven days |
| Absolute active age | 28800 seconds | Positive, finite, at most seven days |
| Retired/checkpoint retention | 86400 seconds | Positive, finite, at most seven days |
| Active sessions | 32 | 1–256 |
| Retired records | 128 | 1–1024 |

Retired records share the same finite capacity: a checkpoint is not guaranteed to
survive until its TTL if older records must be evicted. Activity extends the idle
deadline but never the absolute deadline. Cleanup occurs on store access and in
the server's `service_actions()`, including when the server is otherwise idle.
The [web setup guide](makai-web.md#configuration-reference) maps these values to
environment variables and CLI flags.

## Session transitions

All examples below are request bodies for `POST /api/session`. Tokens and IDs are
placeholders; the API validates their actual formats.

| Intent | Payload fields | Result |
| --- | --- | --- |
| Create an independent case | `{}` | New case, new token, empty interview |
| Replace the active transcript | `previous_session`, optional `request_id` | Same case and unresolved hazard ledger; new token and generation |
| Recover an expired checkpoint | `previous_session`, `recover: true`, optional `request_id` | Same case and original hazard records; new token and generation; recovery notice |
| Acknowledge unavailable history | `previous_session`, `acknowledge_history_loss: true`, `reported_hazards`, `vehicle`, optional `request_id` | New case; positive indicators explicitly re-reported; persistent history-loss notice |

For example, recovering an available checkpoint uses:

```json
{
  "previous_session": "<previous bearer token>",
  "recover": true,
  "request_id": "<unique transition ID>"
}
```

Recovery deliberately does not restore the model transcript, interview answers,
parked confirmation, or absent/unknown safety assessments. It preserves only the
case identity, unresolved positive safety reports, and reported vehicle fields.
The client must show the recovery notice and obtain fresh safety information.

If history is unavailable, recovery creates nothing. After an explicit user
acknowledgement, a separate request may create a new case:

```json
{
  "previous_session": "<previous bearer token>",
  "acknowledge_history_loss": true,
  "request_id": "<unique transition ID>",
  "reported_hazards": ["braking_loss", "steering_loss"],
  "vehicle": {"make": "Example", "model": "Synthetic", "model_year": "2020"}
}
```

This accepts only supported positive flags and bounded reported vehicle fields.
It cannot accept a client transcript, a claimed original report ID/timestamp,
negative hazard assertions, a safe-to-drive claim, or a forged historical ledger.
Re-reports use the new case's identity, current receipt time, and `recovery_report`
channel. The previous case is not represented as restored.

The UI retains a transition ID and exact payload after ambiguous transport or
server failures. An identical retry can retrieve its already-created successor
only while that successor remains active with the same generation and case ID.
Reusing the ID with a changed payload is rejected. The old token cannot read,
mutate, or chat with the successor. If that exact successor has expired, a matching
transition retry can return a limited handoff instead of an active snapshot:

```json
{
  "transition": {
    "status": "session_expired",
    "previous_session": "<successor bearer token>",
    "recoverable": true,
    "message": "<explicit recovery explanation>"
  }
}
```

If its checkpoint is gone, the status is `session_unavailable` and `recoverable`
is false. The client changes only its pending token, keeps the visible draft and
safety state, and presents the ordinary explicit recovery or acknowledgement
control. This never automatically restores a case. A successor replaced elsewhere
or moved to a different generation still fails the original transition contract.

Initial `{}` creation has no equivalent receipt
recovery: a lost initial response can leave an inaccessible empty session until
expiry, within the same capacity limits.

## Errors and client behavior

| HTTP | Code | Client behavior |
| --- | --- | --- |
| 410 | `session_expired`, `recoverable: true` | Preserve draft, visible messages, and pending hazards; offer checkpoint recovery |
| 410 | `session_unavailable`, `recoverable: false` | Explain missing history; require explicit acknowledgement for a new case |
| 410 | `session_retired`, `recoverable: false` | Do not use that token for state changes; use the current successor |
| 409 | `stale_generation` or request/revision conflict | Reject stale work; do not silently replay a state mutation |
| 409 | `vehicle_context_locked` | Keep the urgent case attached to its recorded vehicle; use an independent case for a different vehicle |
| 503 | `session_capacity` | Keep the existing tab state; no active case is evicted to make space |
| 503 | `server_shutting_down` | Preserve visible state; reconnect after the server restarts |

Ordinary case mutations include `session`, `generation`, and `revision`. Once a
case leaves generation zero, omission of generation cannot bypass the mutation
fence. Read-only snapshots retain the legacy shape. Current-generation positive
hazards take priority over an old revision, but never over a generation mismatch.

## Reported vehicle updates

Omitting `vehicle` in a chat request means no garage update. Supplying an empty
object explicitly clears the garage selection and obsolete non-safety context.
After an acknowledged clear, the browser omits further garage updates until the
next edit. Repeated empty drafts with no newly recorded vehicle remain a no-op;
an explicitly requested clear can remove vehicle details collected since then.
The store keeps a bounded marker of the last explicit nonempty selection so repeated
garage drafts cannot undo later guided corrections. Correcting an earlier vehicle
field removes dependent fields instead of mixing the old configuration with the
new identity. Actual changes to reported fields always increment the revision.

An urgent case remains bound to one reported vehicle. Known identity or
configuration fields cannot be changed or cleared after an unresolved report.
Previously unknown details may be added if all supplied known fields agree with
the case. Earlier hazard records keep the exact vehicle context they originally
captured, even if it was incomplete. A separate browser tab creates an independent
case; durable saved vehicle/case ownership remains later work. Positive reports
with an incompatible vehicle still receive deterministic urgent guidance, but the
error does not claim that the new report was recorded in the original case.

The browser pauses ordinary guided answers while a garage change is pending.
Typing a guided option during that pause sends a normal chat request with the
selected vehicle, so the old interview cannot consume it under the previous
vehicle. For an explicit urgent report, `POST /api/action` accepts an optional
`vehicle` field only when `kind` is `hazard`. The server validates and applies that
association atomically with the positive report. Other action kinds reject this
field; generation and incompatible stale-vehicle checks still apply. Local urgent
guidance appears immediately while the report is pending.

## Safety ledger and model boundary

Every supported distinct positive hazard has an immutable, case-scoped report ID,
flag, original reported vehicle context, source, channel, receipt time, and
`unresolved` status. Duplicate submissions preserve the original identity and
provenance. `observed` validity denotes a usable **user report**, not independent
professional verification. Reset, expiry, cancellation, and transcript replacement
cannot mark a hazard absent or certify roadworthiness.

Model-proposed facts are separately labelled `model_proposal`. They cannot write
case evidence or authorize actions. Rejected output contributes neither proposals
nor model memory. Accepted proposals must pass interview field/value validation
and literal quote support, but these checks do not prove semantic entailment.
Claim-level citation support remains a later phase.

## Concurrency and bounded context

The lock order is **ChatService guard, then CaseStore RLock**. No model or network
call runs under the store guard. Retirement cancellation events are set immediately
under the store lock; retirement listeners run after the outermost store lock is
released. Generation/revision checks guard memory commits and case changes. An
expired, reset, replaced, or closed operation cannot commit a late response.

Cancellation removes a turn's retained context contributions, including compacted
facts/notes with provenance. A running answer that may have consumed a cancelled
turn is cancelled too. Python cannot forcibly stop an arbitrary custom provider
that ignores its cancellation event; late results remain rejected and provider
concurrency stays bounded.

Each live conversation generation retains at most 256 chat request IDs and 16
complete response-cache entries. Replaying an evicted response ID cannot call the
model again. Hitting the receipt cap requires an explicit conversation rotation.
Compaction and cancellation do not reconstruct discarded older history.

## Verification scope

Lifecycle unit tests inject clocks and synthetic cancellable providers. HTTP tests
exercise the real server's origin enforcement and transition contracts. Browser
checks use real API calls and an injected clock for expiry and recovery; explicit
transport fixtures test lost receipts and retry presentation. These are software
contract tests, not real-model or automotive accuracy evaluations. The
[Phase 1 audit](phase-1-audit.md#phase-1-verification-gates) records final results.
