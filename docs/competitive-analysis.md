# Competitive feature research and engineering decisions

Research date: December 2026. This initial matrix records publicly described
capabilities, not hands-on product tests, licensed repair content, or verified
comparative performance. Priorities reflect MechIQ's current prototype scope.

| Reference | Publicly described capability | MechIQ opportunity and user benefit | Complexity / priority | Privacy, licensing and safety boundary | Acceptance evidence |
| --- | --- | --- | --- | --- | --- |
| [Bosch ESI[tronic]](https://www.boschaftermarket.com/me/en/equipment/ecu-diagnosis/esitronic/) | Guided troubleshooting; vehicle and fault-code context in AI assistance | Ask targeted follow-ups using structured observations and explicit candidate compatibility | High / P0 | Do not copy workshop manuals or recommend hazardous steps; require source-backed rules | Synthetic branching, unknown and contradiction tests; qualified review before real use |
| [Snap-on diagnostic software](https://www.snapon.com/EN/US/Diagnostics/Information--Software-Products/Diagnostic-Tool-Software) | Filters diagnostic information to the active vehicle and fault | Show relevant questions, scan measurements and evidence rather than every available field | High / P0 | No actuator commands, code clearing, or borrowed proprietary PID limits | Vehicle applicability and relevance tests; explicit unknown coverage |
| [Identifix Direct-Hit](https://www.identifix.com/direct-hit/) | Search technician-verified repair experience by vehicle, symptom and code | Keep hypothesis records distinct from independently verified case outcomes | High / P1 | Do not reproduce subscription repair records; collect only authorized de-identified data | Provenance and verification fields; no self-certification by an AI |
| [BlueDriver compatibility and features](https://us.bluedriver.com/pages/bluedriver-pro-compatibility) | Scan reports, code states and captured measurement snapshots | Versioned read-only scan import with evidence timing and status | Medium / P1 | No live connection or reset commands; do not expose vehicle identifiers | Atomic malformed-data rejection; preserve multiple codes and snapshot times |
| [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence) and [interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) | Checkpointed workflow state and pause/resume for user input | Replayable interview state, fresh safety checks after resume, explicit correction history | Medium / P0 | Keep state local by default; model-generated facts cannot authorize actions | Replay determinism, correction invalidation and hazard-latch tests |
| [NHTSA datasets and APIs](https://www.nhtsa.gov/nhtsa-datasets-and-apis) and [API use policy](https://api.nhtsa.gov/) | US recall information and official data endpoints | A separately labeled recall lookup, not a mechanical diagnosis | Medium / P2 | No bulk VIN lookup, no default upload of personal vehicle data, no worldwide coverage assumption | Market-specific coverage and consent checks; source date and limitations |
| [OWASP 2026 LLM risks](https://genai.owasp.org/top-10-for-llm-applications-2026/) | Catalog of model input, agency, data, supply chain and output risks | Keep the model behind an unprivileged, schema-validated interpretation boundary | High / P0 | No model authority over safety, credentials, file writes, or vehicle commands | Adversarial structured-output tests and model failure fallback |

## Technical reference starting point

DENSO's [starter troubleshooting overview](https://www.densoautoparts.com/reference-starter-troubleshooting/)
and [starting system diagnosis](https://www.densoautoparts.com/starter-system-diagnosis/)
describe multiple causes of slow or absent cranking, including battery supply,
connections, starter circuitry and other mechanical conditions. This supports
distinguishing observed starting behavior rather than labeling a battery or
starter as failed from one symptom. Follow-up questions should ask about prior
observations, not request a live test. Specific repair procedures require
vehicle-specific manufacturer guidance and qualified expertise.

## Product decisions

1. Build a local structured diagnostic interview before an external model.
2. Retain explicit unknowns and contradictory evidence. Separate observation,
   hypothesis, and verification; never infer safe-to-drive status.
3. Use transparent question prioritization based on modeled compatibility,
   not fabricated diagnostic confidence percentages.
4. Keep scan snapshots and diagnostic history reproducible with source and
   time information. No manufacturer-specific thresholds without validation.
5. Start with a focused conversational workspace. Later UI research should
   compare documented accessibility, information density, and keyboard behavior
   before selecting a design; avoid copying branding or distinctive assets.
6. Benchmark user task completion, question relevance, and unsafe output on
   appropriately labeled and consented cases. Synthetic tests measure software
   behavior, not real-world automotive accuracy.

## Next engineering checkpoints

- P0: Merge the safety and interview foundations; connect replay and question
  ranking only after the necessary modules pass protected CI.
- P0: Research and validate starter-system hypotheses and observation questions
  before adding a vehicle-aware catalog.
- P1: Introduce a versioned scan snapshot model with provenance and explicit
  measurement validity, followed by read-only import interfaces.
- P1: Introduce a model-neutral extraction contract that cannot alter confirmed
  safety facts without explicit user confirmation.
- P2: Evaluate privacy-preserving recall lookup and a local web interface.
- Revisit these references when major features change. Record updated review
  dates and acceptance evidence. Do not claim parity with a commercial tool
  from a feature checklist alone.
