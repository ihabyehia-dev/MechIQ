# Interview evidence projection

The conversation, scan imports and future rule engine need a common evidence
contract. The interview projection converts the current active answers into
immutable, attributed observations. The caller supplies a unique snapshot ID
for each retained revision. Do not carry hypothesis references into a revised
snapshot without revalidation.

- Explicit unknown answers remain unknown with no usable value.
- Explicit absence is preserved as a reported value, not verified absence.
- Corrected or invalidated branch answers are excluded from the active snapshot.
- Resume removes previous non-urgent safety responses until refreshed.
- Urgent reports remain latched by the session.
- Parking confirmation is not a vehicle observation.
- No measurement units, timestamps, confidence or fault meanings are invented.

Historical events are retained separately by the session. This adapter neither
interprets free text nor changes the safety gate. The evidence is a user
report, not proof that a vehicle is safe or that a component failed. No
external services or storage are introduced.
