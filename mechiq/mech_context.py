"""Bounded, attributed conversational context; never confirmed case evidence.

The transcript and its compacted context have different retention limits. Keep
the originating request on every compacted contribution so cancellation can
remove it after its full turn has left the prompt window. Superseded context is
discarded conservatively; cancellation does not reconstruct discarded history.
"""
from dataclasses import dataclass, field
import re


_IDENTITY = frozenset({"make", "model", "model_year"})
_CONFIGURATION = frozenset({"engine", "powertrain", "transmission", "market"})
_VEHICLE = _IDENTITY | _CONFIGURATION | {"mileage"}
_CONTEXT_HINT = re.compile(
    r"\b(?:my (?:car|vehicle|engine)|i (?:have|drive|own)|actually|correction|model year)\b"
    r"|سيارتي|عندي|قصدي|تصحيح|موديل", re.I)
_MAX_NOTES = 6


@dataclass(slots=True)
class ConversationContext:
    """Only the active vehicle's unconfirmed context, with bounded provenance."""

    profile: dict = field(default_factory=dict)
    garage: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    garage_request_id: str | None = None
    history_start: int = 0

    def _boundary(self, position):
        self.notes.clear()
        self.history_start = max(self.history_start, position)

    def apply(self, turn):
        request_id = turn["request_id"]
        position = turn["position"]
        supplied = turn.get("vehicle")
        if supplied is not None and supplied != self.garage:
            # A changed selection replaces all vehicle-specific context. An
            # unchanged draft must not overwrite a later chat correction.
            self.profile.clear()
            self._boundary(position)
            self.garage = dict(supplied)
            self.garage_request_id = request_id
            for key, value in supplied.items():
                if value:
                    self.profile[key] = {
                        "key": key, "value": value, "quote": value,
                        "source": "garage", "request_id": request_id,
                    }

        updated = {fact["key"]: fact for fact in turn["facts"]}
        changed = {key for key in updated if key in self.profile
                   and self.profile[key]["value"] != updated[key]["value"]}
        if changed:
            self._boundary(position)
            # Symptom interpretations must be reconsidered after a correction.
            obsolete = set(self.profile) - _VEHICLE
            if changed & _IDENTITY:
                obsolete.update(set(self.profile) - _IDENTITY)
                if "make" in changed:
                    obsolete.update({"model", "model_year"})
                if "model" in changed:
                    obsolete.update({"make", "model_year"})
            if changed & _CONFIGURATION:
                obsolete.update(_CONFIGURATION)
            for key in obsolete - updated.keys():
                self.profile.pop(key, None)

        for fact in turn["facts"]:
            # A literal quotation limits extraction but cannot prove its meaning.
            # The explicit user-confirmation API alone creates case evidence.
            self.profile[fact["key"]] = {
                **fact, "source": "model_proposal", "request_id": request_id,
            }

        text = turn["text"]
        if text and (not self.notes or _CONTEXT_HINT.search(text)):
            note = {"text": text[:500], "request_id": request_id}
            if self.notes and self.notes[-1]["text"] == note["text"]:
                self.notes[-1] = note
            else:
                self.notes.append(note)
                del self.notes[:-_MAX_NOTES]

    def forget(self, request_id):
        """Remove surviving compacted contributions from a cancelled request."""
        affected = (any(item["request_id"] == request_id for item in self.profile.values())
                    or any(note["request_id"] == request_id for note in self.notes)
                    or self.garage_request_id == request_id)
        self.profile = {key: item for key, item in self.profile.items()
                        if item["request_id"] != request_id}
        self.notes[:] = [note for note in self.notes
                         if note["request_id"] != request_id]
        if self.garage_request_id == request_id:
            self.garage.clear()
            self.garage_request_id = None
        return affected

    def public_profile(self):
        return [{key: value for key, value in item.items() if key != "request_id"}
                for item in self.profile.values()]

    def public_notes(self):
        return [note["text"] for note in self.notes]
