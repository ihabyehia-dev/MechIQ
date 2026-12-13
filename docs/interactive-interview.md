# Interactive diagnostic interview

Run the dependency-free prototype from the repository root:

```sh
python -m mechiq.interview_cli
```

The interview collects vehicle details, explicitly screens urgent safety indicators, then selects questions based on the concern and previous answers. For example, a conventional engine reported to crank slowly triggers different follow-ups from one reported to crank normally. Noise and drivability have separate paths. Unknown or unsupported inputs can result in abstention. A new urgent safety report must interrupt the interview. In the CLI, enter a command such as `hazard overheating_warning` at any prompt; the available flags are listed at startup. Free-form descriptions are stored, not interpreted, so users must explicitly answer safety questions or use the hazard command.

At any question, enter `answers` to inspect the current answer identifiers, or `correct <question_id> <answer>` to revise a previous non-safety answer. Later incompatible answers are discarded and the interview asks the appropriate follow-up. An explicit hazard command stops immediately, even when session history cannot accept another event.

The reusable question planner accepts structured, already interpreted answers. It can prefill previously supplied vehicle details and avoid asking the same question twice. The CLI currently accepts documented choices, not arbitrary conversational interpretations. It is local, in-memory and does not connect to a vehicle, service or model.

The current output suggests broad inspection areas, not a ranked list of verified failed parts. Rules are illustrative engineering hypotheses and require qualified automotive validation. No live tests, repair instructions or permission to drive are supplied.

Future work: a language-model adapter with strict schema validation and explicit user confirmation of ambiguous safety or vehicle facts; evidence-linked candidate ranking with source-backed, configuration-aware rules; more discriminating follow-up selection; integration with scan data, a local conversational UI, and replayable evaluation cases. The safety gate must remain deterministic and outside the model's authority.
