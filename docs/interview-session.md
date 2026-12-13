# Replayable interview sessions

Inspiration: LangGraph's documentation explains the value of thread-scoped
checkpointing for continuing interrupted conversations and validating human
input:
https://docs.langchain.com/oss/python/langgraph/persistence
https://docs.langchain.com/oss/python/langgraph/interrupts
Reviewed December 2026.

MechIQ implements its own small, dependency-free event model. An immutable
session is reconstructed by replaying validated answers, explicit corrections,
and safety updates. A correction invalidates later non-safety answers to
prevent stale answers being reused in a changed diagnostic branch. A reported
urgent hazard cannot be erased by a correction.

The model supports in-memory replay, not a database or authentication layer.
Do not trust event history from a client as proof of a safety assessment.
Before resuming a saved session, call resume and obtain a fresh parking
confirmation. This conservative initial version intentionally discards later
non-safety answers on resume. Previously supplied safety observations still
describe historical reports, not proof that conditions have not changed.

No personal information is sent to a model or network service.
