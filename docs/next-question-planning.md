# Next-best-question planning

The first interactive interview uses deterministic symptom-specific paths. This
independent module adds an original, reusable prioritization heuristic for a
future evidence-linked question catalog.

## Industry inspiration

- Bosch ESI[tronic] publishes descriptions of guided troubleshooting and AI
  assistance that combines vehicle data and fault codes with technical content:
  https://www.boschaftermarket.com/me/en/equipment/ecu-diagnosis/esitronic/
- Snap-on documents a vehicle- and fault-specific workflow that filters
  relevant information instead of displaying everything at once:
  https://www.snapon.com/EN/US/Diagnostics/Information--Software-Products/Diagnostic-Tool-Software

Reviewed December 2026. These are product workflow references, not sources
for mechanical rules, measured diagnostic accuracy, or permission to copy
proprietary content. The implementation does not reproduce either product.

## Method

A caller supplies a bounded list of still-plausible candidates and validated
questions. Each question declares possible answers and any documented
candidate-specific compatibility sets. A missing prediction is unconstrained.
For each informative answer the planner counts compatible candidates, then
prefers the largest minimum reduction across modeled reachable outcomes.
Unweighted mean reduction breaks ties, followed by the question identifier.

The caller must exclude unsafe questions and handle safety triage first.
Unknown responses must preserve candidates and mark the question answered,
rather than prune the possibilities. An unmodeled answer or a zero-compatible
result indicates the need to reconsider the model, not a diagnosis. The
planner only ranks questions and does not itself eliminate candidates.

Counts are structural properties of a supplied model, not confidence scores,
probabilities, or evidence that a specific fault exists. Predictions need
source and applicability validation before use in real vehicle diagnosis.
This PR does not integrate the planner into the interview yet.
