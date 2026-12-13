# Diagnostic and safety contract

## Intended workflow

1. Establish vehicle context (market, model year, make, model, powertrain where known).
2. Collect reported symptoms, operating conditions and structured safety indicators.
3. Run a deterministic safety gate before proposing a diagnosis.
4. Collect available read-only evidence (DTCs, freeze-frame and live measurements, with source, units and time).
5. Generate and rank plausible fault hypotheses with supporting and contradictory observations.
6. Request the next safe, discriminating observation or professional inspection.
7. Produce an advisory report with unresolved uncertainty, provenance, and urgency.

## Non-negotiable boundaries

- A reported fire, smoke, loss of braking/steering, critical oil-pressure or overheating indication must interrupt normal diagnosis and direct the user toward safe stopping and appropriate emergency/roadside assistance. Never ask a driver to operate the application while driving.
- Missing or ambiguous safety information is not a negative finding. No result declares a vehicle safe to drive.
- Do not clear diagnostic codes, run actuators, change calibrations, bypass safety systems, or propose hazardous live tests.
- Do not present unverified diagnostic suggestions as confirmed failures. Do not invent measurements, trouble codes, repair prices, manufacturer instructions, or calibrated confidence percentages.
- Hybrid/high-voltage, airbag, brake, fuel and other high-risk repair procedures require appropriate professional expertise.
- Default to local processing. Any future remote model or vehicle-data lookup requires explicit authorization, minimization and a documented privacy boundary.

## Evidence contract

Every observation should carry its source, value, units (if applicable), timestamp (if known), and validity. Record unknown separately from false. A hypothesis cites observation identifiers and identifies its limitations. A fault becomes confirmed only when a qualified verification process supplies the relevant evidence; an LLM cannot self-certify confirmation.

Generic OBD data is primarily emissions-related and does not cover every vehicle system. A code describes a detected condition and is not a component-replacement instruction. Recall information is a separate lookup, not a diagnosis. Coverage depends on market, year, manufacturer, vehicle configuration and source.

## Initial engineering sequence

- Dependency-light Python core, versioned data contracts and cross-platform CI.
- Structured safety intake and conservative deterministic triage.
- DTC parsing and provenance-preserving evidence validation.
- Rule-based hypotheses, conflict handling and abstention.
- Read-only scan imports, vehicle identity and source-backed recall lookup.
- Optional model assistance, with schema validation and deterministic safety policy.
- User interface, replayable evaluations and technician review.

Each feature requires appropriate tests. Additional focused test PRs are appropriate for independent edge cases and integration verification; essential correctness tests belong with the feature. Never merge a knowingly failing test suite.

## Release gates

Synthetic tests demonstrate software behavior, not real diagnostic accuracy. Before real-world use, obtain rights to reference data, establish qualified automotive review, test on representative confirmed cases, evaluate dangerous false reassurance and out-of-distribution inputs, and validate hardware integrations. Do not claim replacement of a mechanic.

## Primary source starting points

- [US EPA — On-Board Diagnostic regulations and requirements Q&A](https://nepis.epa.gov/Exe/ZyPURL.cgi?Dockey=P100LW9G.TXT): emissions-related OBD scope.
- [NHTSA — vehicle recall search](https://www.nhtsa.gov/recalls): US recall lookup and coverage limitations; not comprehensive international recall coverage.
- [NHTSA — datasets and APIs](https://www.nhtsa.gov/nhtsa-datasets-and-apis): future read-only vehicle recall integration.

These links are starting points, not a licensed repair manual or a validated diagnostic knowledge base.
