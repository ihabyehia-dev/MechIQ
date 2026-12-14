# MAKAI / MechIQ

**MAKAI — Engineered with Intelligence.**

MAKAI is the automotive web platform, Mech AI is the assistant, and MechIQ is the underlying research engine.

An experimental, evidence-grounded automotive diagnostic agent. MechIQ aims to organize symptoms, vehicle context, diagnostic trouble codes and read-only measurements into prioritized, explainable diagnostic hypotheses.

> **Development status:** interactive research prototype. No validated diagnostic engine, vehicle connection, or repair recommendation system is available yet.

## Try the MAKAI local web preview

```sh
python -m mechiq.makai_web --photos
```

Open http://127.0.0.1:8765. This local-only research preview includes a white, photo-led multi-page component catalog (optional one-time licensed photo download) and a structured Mech AI interview connected to the real engine. An optional local Ollama model can enable open-ended automotive chat; the default offline mode remains functional without it. It does not sell parts or establish vehicle roadworthiness. See [web preview documentation](docs/makai-web.md).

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
