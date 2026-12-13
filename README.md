# MechIQ

**Intelligent Diagnostics. Smarter Repairs.**

An experimental, evidence-grounded automotive diagnostic agent. MechIQ aims to organize symptoms, vehicle context, diagnostic trouble codes and read-only measurements into prioritized, explainable diagnostic hypotheses.

> **Development status:** design and engineering foundation. No validated diagnostic engine, vehicle connection, or repair recommendation system is available yet.

## Scope

- Start with conventional passenger vehicles and structured symptom intake.
- Treat diagnostic trouble codes as observations, not proof that a specific part has failed.
- Ask for missing information and distinguish unverified hypotheses from confirmed findings.
- Prioritize safety escalation over fault ranking. Never certify that a vehicle is safe to drive.
- Use read-only vehicle data; no ECU writes, code clearing, actuator commands, or automatic repairs.
- Do not require a VIN, registration number, or external AI account for the local prototype.

See the [diagnostic and safety contract](docs/diagnostic-contract.md) for the evidence model, release gates and initial implementation sequence.

MechIQ is a private research project, not a replacement for a qualified mechanic or emergency assistance.
