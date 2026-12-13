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
Before resuming a saved session, call resume to require fresh parking and
safety confirmation. Previously reported urgent hazards remain latched.
Other historical diagnostic answers are retained; the user can correct
outdated details before relying on any new advisory.

No personal information is sent to a model or network service.
