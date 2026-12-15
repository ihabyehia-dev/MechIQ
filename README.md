# MAKINA / MechIQ

**MAKINA — Engineered with Intelligence.**

MAKINA is the automotive web platform, Mech AI is the assistant, and MechIQ is the underlying research engine.

The local launch module, configuration variables, and saved browser keys retain their existing internal names for backward compatibility.

An experimental, evidence-grounded automotive diagnostic agent. MechIQ aims to organize symptoms, vehicle context, diagnostic trouble codes and read-only measurements into prioritized, explainable diagnostic hypotheses.

> **Development status:** interactive research prototype. No validated diagnostic engine, vehicle connection, or repair recommendation system is available yet.

## Try the MAKINA local web preview

```sh
python -m mechiq.makai_web --photos
```

Open http://127.0.0.1:8765. The black/charcoal website combines red performance highlights, blue controls, teal garage panels, and violet and amber category accents. It has one **Ask MECH AI** launcher, opening an animated, opaque centered chat over a blurred backdrop. A configured local Ollama model provides multi-turn automotive conversation; optional server-side Brave Search supplies validated source links. Without a model, the assistant clearly identifies its limited offline mode. Model and search credentials are not included. The catalog remains illustrative, with no commercial inventory or verified fitment. See the [PowerShell setup, connection checks, privacy boundary, and testing guide](docs/makai-web.md).

## Reliability foundation

Conversation lifetimes are bounded. Expiry offers explicit recovery of retained
vehicle context and unresolved safety reports; missing history requires a clear
acknowledgement before a new case is created. Multiple distinct hazards remain
recorded with their original vehicle context and receipt time. Rejected model
answers cannot contribute facts or conversation memory, and retries, cancellation,
and replacement conversations are guarded against stale work.

See the [Phase 1 audit and verification record](docs/phase-1-audit.md),
[session and recovery API contract](docs/session-lifecycle.md), and
[six-phase roadmap](docs/roadmap.md). Durable accounts, claim-level source support,
an integrated evidence-ranked diagnostic workflow, and real-model evaluation remain
later work. Passing software checks does not establish automotive accuracy.

## Try the local interview

With Python 3.12 or newer, run from the repository root:

```sh
python -m mechiq.interview_cli
```

The interview accepts structured answers, tracks context and supports corrections during a session. It offers broad inspection areas, not confirmed faults or repair instructions. See the [interview guide](docs/interactive-interview.md).

## Scope

- Start with conventional passenger vehicles and structured symptom intake.
- Treat diagnostic trouble codes as observations, not proof that a specific part has failed.
- Ask for missing information and distinguish unverified hypotheses from confirmed findings.
- Prioritize safety escalation over fault ranking. Never certify that a vehicle is safe to drive.
- Use read-only vehicle data; no ECU writes, code clearing, actuator commands, or automatic repairs.
- Do not require a VIN, registration number, or external AI account for the local prototype.

See the [diagnostic and safety contract](docs/diagnostic-contract.md) for the evidence model, release gates and initial implementation sequence.

MechIQ is a public research prototype, not a replacement for a qualified mechanic or emergency assistance.
