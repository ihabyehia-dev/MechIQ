"""Synthetic provider regressions; these do not evaluate a live language model."""
import json
from threading import Event, Thread
import unittest
from unittest.mock import patch

from mechiq.makai_api import CaseStore, RequestError
from mechiq.mech_chat import ChatService
from mechiq.mech_model import validate_output
from mechiq.safety import SafetyFlag
from mechiq.session_lifecycle import SessionPolicy


def answer(reply="Which details have you already observed?", *, intent="diagnostic", facts=(), citations=()):
    return {"intent": intent, "reply": reply, "facts": list(facts), "citations": list(citations)}


def fact(key, value, quote=None):
    return {"key": key, "value": value, "quote": value if quote is None else quote}


class RecordingProvider:
    def __init__(self, result=None):
        self.result = result if result is not None else answer()
        self.messages = []

    def complete(self, messages):
        self.messages.append(messages)
        return self.result(messages) if callable(self.result) else self.result


class ResponseIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.store = CaseStore()
        self.addCleanup(self.store.close)
        self.state = self.store.create({})
        self.provider = RecordingProvider()
        self.chat = ChatService(self.store, self.provider)

    def payload(self, text, **extra):
        return {"session": self.state["session"], "revision": self.state["revision"],
                "generation": self.state["generation"], "text": text,
                "component": "", "active": False, **extra}

    def send(self, text, **extra):
        result = self.chat.message(self.payload(text, **extra))
        self.state = result["state"]
        return result

    def context(self):
        return json.loads(self.provider.messages[-1][-1]["content"])["context"]

    def test_rejected_reply_discards_all_proposals_and_conversation_contributions(self):
        cases = (
            ("Replace the battery.", "unsafe_reply"),
            ("", "empty_reply"),
            ("No danger; your car is safe.", "unsafe_reply"),
        )
        for reply, reason in cases:
            with self.subTest(reply=reply):
                self.chat.clear(self.state["session"])
                self.provider.result = answer(reply, facts=[fact("make", "Toyota")])
                result = self.send("My car is a Toyota", request_id="request-rejected")
                self.assertEqual(result["mode"], "model_rejected")
                self.assertEqual(result["rejected_reason"], reason)
                self.assertEqual(result["facts"], [])
                self.assertEqual(result["state"]["answers"], {})
                self.assertEqual(self.chat._history(self.state), [])
                self.provider.result = answer()
                self.send("What do you remember?", request_id="request-after-rejection")
                self.assertEqual(self.context()["user_reported_context"], [])
                self.assertEqual(self.context()["remembered_user_statements"], [])

    def test_uncited_search_fallback_and_unknown_citation_do_not_keep_facts(self):
        for text, citations in (("Search the web for my Toyota recalls", []),
                                ("My car is a Toyota", ["src_invented"])):
            with self.subTest(text=text):
                self.chat.clear(self.state["session"])
                self.provider.result = answer("This is a verified vehicle fact.",
                                              facts=[fact("make", "Toyota")], citations=citations)
                result = self.send(text)
                self.assertEqual(result["mode"], "model_rejected")
                self.assertEqual(result["facts"], [])
                self.assertEqual(result["rejected_reason"], "unverified_sources")
                self.assertEqual(self.chat._history(self.state), [])

    def test_invalid_structured_output_and_model_action_have_no_memory_or_evidence_effect(self):
        for result in ({"unexpected": True},
                       {**answer(facts=[fact("make", "Toyota")]), "action": {"kind": "reset"}},
                       answer(facts=[{"key": "make", "value": "Toyota", "quote": "Toyota", "confirmed": True}])):
            with self.subTest(result=result):
                self.provider.result = result
                response = self.send("My car is a Toyota")
                self.assertEqual(response["mode"], "model_unavailable")
                self.assertEqual(response["facts"], [])
                self.assertEqual(response["state"]["answers"], {})
                self.assertEqual(self.chat._history(self.state), [])
        self.provider.result = {"unexpected": True}
        known_question = self.send("What is a turbocharger?")
        self.assertEqual(known_question["mode"], "model_unavailable")
        self.assertEqual(known_question["facts"], [])
        self.assertEqual(self.chat._history(self.state), [])

    def test_valid_proposals_remain_unconfirmed_and_separate_cases_do_not_share_them(self):
        self.provider.result = answer(facts=[fact("make", "Toyota")])
        result = self.send("My car is a Toyota")
        self.assertEqual(result["facts"], [fact("make", "Toyota")])
        self.assertEqual(result["state"]["evidence"], [])
        self.provider.result = answer()
        self.send("What else do you need?")
        self.assertEqual(self.context()["user_reported_context"][0]["source"], "model_proposal")
        self.assertEqual(self.context()["reported_answers"], {})
        self.state = self.store.create({})
        self.send("What do you remember about my vehicle?")
        self.assertEqual(self.context()["user_reported_context"], [])
        self.assertEqual(self.context()["remembered_user_statements"], [])
        self.assertEqual(len(self.provider.messages[-1]), 1)

    def test_fact_proposals_require_both_documented_values_and_literal_quote_support(self):
        text = "My Toyota has a battery electric powertrain, normal crank and 90000 km; I am not sure."
        result = validate_output(answer(facts=[
            fact("make", "Toyota"),
            fact("powertrain", "battery_electric", "battery electric"),
            fact("cranking", "normal_crank", "normal crank"),
            fact("mileage", "90000 km"),
            fact("model_year", "Toyota"),
            fact("warning", "no", "normal crank"),
            fact("ready_state", "yes", "not sure"),
            fact("category", "unlisted-option", "unlisted-option"),
            fact("engine", "V8", "Toyota"),
        ]), text)
        self.assertEqual([item["key"] for item in result["facts"]],
                         ["make", "powertrain", "cranking", "mileage"])
        for proposal in (fact("cranking", "yes", "yes"),
                         fact("powertrain", "battery_electric", "My car")):
            with self.subTest(proposal=proposal):
                self.assertEqual(validate_output(answer(facts=[proposal]), "My car, yes")["facts"], [])
        # Removing a comma can silently reinterpret a decimal in another locale.
        self.assertEqual(validate_output(answer(facts=[fact("mileage", "50 km", "5,0 km")]),
                                         "The recorded mileage is 5,0 km")["facts"], [])

    def test_duplicate_fact_keys_do_not_choose_an_arbitrary_interpretation(self):
        result = validate_output(answer(facts=[fact("make", "Toyota"), fact("make", "Honda"),
                                              fact("model_year", "2018")]),
                                 "Is it a Toyota or Honda? The year is 2018.")
        self.assertEqual(result["facts"], [fact("model_year", "2018")])

    def test_vehicle_change_removes_old_facts_notes_and_turns_from_the_next_prompt(self):
        self.provider.result = answer(facts=[fact("mileage", "90000 km"),
                                             fact("cranking", "slow_crank", "slow crank")])
        old_text = "My car has 90000 km and a slow crank."
        self.send(old_text, vehicle={"make": "Toyota", "model": "Corolla", "model_year": "2015"})
        self.provider.result = answer()
        self.send("I selected another vehicle", vehicle={"make": "Honda", "model": "Civic", "model_year": "2020"})
        profile = {item["key"]: item["value"] for item in self.context()["user_reported_context"]}
        self.assertEqual(profile, {"make": "Honda", "model": "Civic", "model_year": "2020"})
        self.assertEqual(self.context()["remembered_user_statements"], [])
        self.assertNotIn(old_text, json.dumps(self.provider.messages[-1]))
        self.assertEqual(len(self.provider.messages[-1]), 1)

    def test_changed_garage_does_not_send_previous_confirmed_interview_answers(self):
        answers = [("parked", "yes"), *((flag.value, "absent") for flag in SafetyFlag),
                   ("make", "Toyota"), ("model", "Corolla")]
        for key, value in answers:
            self.state = self.store.action({"session": self.state["session"], "revision": self.state["revision"],
                                           "generation": self.state["generation"], "kind": "answer",
                                           "question_id": key, "value": value})
        self.send("Explain the engine", vehicle={"make": "Honda", "model": "Civic", "model_year": "2020"})
        self.assertEqual(self.context()["reported_answers"], {})
        self.assertTrue(self.context()["context_notice"])
        self.assertEqual(self.state["question"]["id"], "parked")

    def test_omitted_vehicle_retains_context_but_explicit_clear_removes_it(self):
        self.provider.result = answer(facts=[fact("mileage", "90000 km")])
        original = "My car has 90000 km"
        self.send(original, vehicle={"make": "Toyota", "model": "Corolla", "model_year": "2015"})
        self.provider.result = answer()
        self.send("Explain how its engine works")
        self.assertEqual(self.context()["garage_vehicle"]["make"], "Toyota")
        self.assertIn(original, json.dumps(self.provider.messages[-1]))
        self.send("Clear the selected vehicle", vehicle={})
        self.assertEqual(self.state["reported_vehicle"], {})
        self.assertEqual(self.context()["garage_vehicle"], {})
        self.assertEqual(self.context()["user_reported_context"], [])
        self.assertEqual(self.context()["remembered_user_statements"], [])
        self.assertEqual(len(self.provider.messages[-1]), 1)
        self.send("Explain an engine concept", vehicle={})
        self.assertEqual(len(self.provider.messages[-1]), 3)
        self.assertNotIn(original, json.dumps(self.provider.messages[-1]))

    def test_explicit_clear_survives_a_rejected_reply_and_an_omitted_later_draft(self):
        self.provider.result = answer(facts=[fact("engine", "2.0L"), fact("mileage", "90000 km")])
        self.send("My Toyota has a 2.0L engine and 90000 km", vehicle={"make": "Toyota"})
        self.provider.result = answer("Replace the battery.")
        rejected = self.send("Clear the selected vehicle", vehicle={})
        self.assertEqual(rejected["mode"], "model_rejected")
        self.assertEqual(rejected["state"]["reported_vehicle"], {})
        self.assertEqual(self.chat._history(self.state), [])
        self.provider.result = answer()
        self.send("What vehicle details remain?")
        self.assertEqual(self.context()["garage_vehicle"], {})
        self.assertEqual(self.context()["user_reported_context"], [])
        self.assertEqual(self.context()["remembered_user_statements"], [])
        self.assertEqual(len(self.provider.messages[-1]), 1)

    def test_first_explicit_clear_also_discards_unconfirmed_conversational_vehicle(self):
        self.provider.result = answer(facts=[fact("make", "Toyota")])
        self.send("My car is a Toyota")
        self.provider.result = answer()
        self.send("Clear the vehicle context", vehicle={})
        self.assertEqual(self.context()["user_reported_context"], [])
        self.assertEqual(self.context()["remembered_user_statements"], [])
        self.assertEqual(len(self.provider.messages[-1]), 1)

    def test_urgent_vehicle_clear_or_replacement_is_rejected_without_relabelling_hazards(self):
        self.send("Explain my vehicle", vehicle={"make": "Toyota", "model": "Corolla"})
        self.send("My brakes don't work")
        original = self.state
        calls = len(self.provider.messages)
        for vehicle in ({}, {"make": "Honda", "model": "Civic"}):
            with self.subTest(vehicle=vehicle):
                with self.assertRaises(RequestError) as caught:
                    self.send("Discuss this vehicle", vehicle=vehicle)
                self.assertEqual(caught.exception.status, 409)
                self.assertEqual(caught.exception.code, "vehicle_context_locked")
                with self.store.guard(original["session"], original["generation"]) as latest:
                    self.assertEqual(latest["reported_vehicle"], original["reported_vehicle"])
                    self.assertEqual(latest["hazards"], original["hazards"])
        self.assertEqual(len(self.provider.messages), calls)

    def test_structured_vehicle_correction_cannot_restore_obsolete_declaration_in_chat(self):
        answers = [("parked", "yes"), *((flag.value, "absent") for flag in SafetyFlag),
                   ("make", "Toyota"), ("model", "Corolla"), ("model_year", "2015"),
                   ("market", "Example market"), ("powertrain", "gasoline"),
                   ("engine", "2.0L"), ("transmission", "automatic"), ("mileage", "90000 km")]
        for key, value in answers:
            self.state = self.store.action({"session": self.state["session"], "revision": self.state["revision"],
                                           "generation": self.state["generation"], "kind": "answer",
                                           "question_id": key, "value": value})
        self.send("Explain this vehicle")
        self.state = self.store.action({"session": self.state["session"], "revision": self.state["revision"],
                                       "generation": self.state["generation"], "kind": "correct",
                                       "question_id": "make", "value": "Honda"})
        self.send("What vehicle details are still known?")
        self.assertEqual(self.context()["garage_vehicle"], {"make": "Honda"})
        self.assertEqual({item["key"]: item["value"] for item in self.context()["user_reported_context"]},
                         {"make": "Honda"})
        self.assertNotIn("Corolla", json.dumps(self.provider.messages[-1]))
        self.assertNotIn("2.0L", json.dumps(self.provider.messages[-1]))

    def test_correction_invalidates_dependent_context_and_superseded_notes(self):
        self.provider.result = answer(facts=[fact("model", "Corolla"), fact("engine", "2.0L"),
                                             fact("mileage", "90000 km"), fact("cranking", "slow_crank", "slow crank")])
        original = "My car is a Corolla with a 2.0L engine, 90000 km and a slow crank."
        self.send(original)
        self.provider.result = answer("Thanks for the correction.", intent="correction", facts=[fact("model", "Civic")])
        self.send("Actually it is a Civic")
        self.provider.result = answer()
        self.send("What details are still needed?")
        self.assertEqual({item["key"]: item["value"] for item in self.context()["user_reported_context"]},
                         {"model": "Civic"})
        self.assertNotIn(original, json.dumps(self.provider.messages[-1]))
        self.assertEqual(self.context()["remembered_user_statements"], ["Actually it is a Civic"])

    def test_cancelling_a_compacted_turn_removes_its_surviving_fact_and_note(self):
        self.provider.result = answer(facts=[fact("make", "Toyota")])
        original = "My car is a Toyota"
        self.send(original, request_id="request-compacted")
        self.provider.result = answer()
        for index in range(21):
            self.send(f"Explain engine principle {index}", request_id=f"request-later-{index}")
        self.chat.cancel({"session": self.state["session"], "generation": self.state["generation"],
                          "request_id": "request-compacted"})
        self.send("What vehicle details do you retain?")
        self.assertEqual(self.context()["user_reported_context"], [])
        self.assertNotIn(original, self.context()["remembered_user_statements"])
        with self.assertRaises(RequestError):
            self.send(original, request_id="request-compacted")

    def test_completed_request_remains_fenced_after_its_cached_response_is_evicted(self):
        first = self.payload("Explain an engine", request_id="request-oldest")
        self.chat.message(first)
        for index in range(16):
            self.send(f"Explain engine principle {index}", request_id=f"request-cache-{index}")
        history = self.chat._history(self.state)
        with self.assertRaises(RequestError) as caught:
            self.chat.message(first)
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(len(self.provider.messages), 17)
        self.assertEqual(self.chat._history(self.state), history)

    def test_cancelling_prior_context_invalidates_a_newer_generation_using_it(self):
        self.provider.result = answer(facts=[fact("make", "Toyota")])
        self.send("My car is a Toyota", request_id="request-context-origin")
        started = Event()
        errors = []
        class WaitingProvider:
            def complete_cancellable(self, messages, cancel_event):
                started.set()
                if not cancel_event.wait(2):
                    raise AssertionError("Cancelled context did not invalidate the running response")
                return answer("An answer derived from the old vehicle.")
        self.chat.provider = WaitingProvider()
        pending = self.payload("What does that mean for my car?", request_id="request-uses-old-context")
        def work():
            try:
                self.chat.message(pending)
            except Exception as exc:
                errors.append(exc)
        worker = Thread(target=work)
        worker.start()
        try:
            self.assertTrue(started.wait(1))
            self.chat.cancel({"session": self.state["session"], "generation": self.state["generation"],
                              "request_id": "request-context-origin"})
        finally:
            worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], RequestError)
        self.assertEqual(self.chat._history(self.state), [])
        self.chat.provider = self.provider
        self.provider.result = answer()
        self.send("Which vehicle details remain?")
        self.assertEqual(self.context()["user_reported_context"], [])

    def test_request_receipts_have_a_generation_limit_without_silent_eviction(self):
        with patch("mechiq.mech_chat._MAX_REQUEST_IDS", 3):
            for index in range(3):
                self.send(f"Explain engine principle {index}", request_id=f"request-limit-{index}")
            with self.assertRaises(RequestError) as caught:
                self.send("A fourth request", request_id="request-limit-extra")
            self.assertEqual(caught.exception.status, 409)
            self.assertIn("request limit", str(caught.exception))
            self.assertEqual(len(self.provider.messages), 3)
            self.chat.cancel({"session": self.state["session"], "request_id": "request-limit-0"})
            with self.assertRaises(RequestError):
                self.send("Explain engine principle 0", request_id="request-limit-0")

    def test_duplicate_vehicle_change_retry_returns_the_same_response_without_another_model_call(self):
        self.send("My first vehicle", vehicle={"make": "Toyota", "model": "Corolla"})
        payload = self.payload("My other vehicle", vehicle={"make": "Honda", "model": "Civic"},
                               request_id="request-vehicle-change")
        first = self.chat.message(payload)
        second = self.chat.message(dict(payload))
        self.assertEqual(second, first)
        self.assertEqual(len(self.provider.messages), 2)

    def test_stale_generation_cancellation_and_retirement_do_not_remove_newer_memory(self):
        old = self.state
        self.state = self.store.action({"session": old["session"], "revision": old["revision"],
                                       "generation": old["generation"], "kind": "reset",
                                       "question_id": "", "value": ""})
        self.send("Explain the current engine", request_id="request-current-generation")
        history = self.chat._history(self.state)
        with self.assertRaises(RequestError):
            self.chat.cancel({"session": old["session"], "generation": old["generation"],
                              "request_id": "request-current-generation"})
        with self.assertRaises(RequestError):
            self.chat.cancel({"session": old["session"], "request_id": "request-current-generation"})
        missing_generation = self.payload("My brakes don't work", request_id="request-no-generation")
        del missing_generation["generation"]
        with self.assertRaises(RequestError):
            self.chat.message(missing_generation)
        self.chat._retire(old["session"], old["generation"], "reset")
        with self.assertRaises(RequestError):
            self.chat._get_memory(old)
        self.assertEqual(self.chat._history(self.state), history)

    def test_hazard_generation_check_is_atomic_with_the_hazard_write(self):
        original_action = self.chat._action
        def reset_after_read(*args, **kwargs):
            state = original_action(*args, **kwargs)
            self.state = self.store.action({"session": state["session"], "revision": state["revision"],
                                           "generation": state["generation"], "kind": "reset",
                                           "question_id": "", "value": ""})
            return state
        old_request = self.payload("My brakes don't work", request_id="request-old-hazard")
        with patch.object(self.chat, "_action", side_effect=reset_after_read):
            with self.assertRaises(RequestError) as caught:
                self.chat.message(old_request)
        self.assertEqual(caught.exception.status, 409)
        self.assertIn("Do not continue", str(caught.exception))
        self.assertFalse(self.state["urgent"])
        self.assertEqual(self.state["hazards"], [])

    def test_all_direct_hazards_bypass_model_even_after_a_prior_urgent_report(self):
        first = self.send("My brakes don't work")
        result = self.send("Smoke is coming from my engine now and I cannot steer")
        self.assertTrue(first["state"]["urgent"])
        self.assertEqual(result["mode"], "safety")
        self.assertEqual({item["flag"] for item in result["state"]["hazards"]},
                         {"braking_loss", "fire_or_smoke", "steering_loss"})
        self.assertEqual(self.provider.messages, [])

    def test_new_urgent_revision_discards_proposals_even_if_the_case_was_already_urgent(self):
        self.send("My brakes don't work")
        def report_during_generation(messages):
            self.store.report_hazards(self.state["session"], self.state["generation"],
                                      (SafetyFlag.FIRE_OR_SMOKE,))
            return answer("A previous explanation.", facts=[fact("make", "Toyota")])
        self.provider.result = report_during_generation
        result = self.send("My car is a Toyota")
        self.assertEqual(result["mode"], "safety")
        self.assertEqual(result["facts"], [])
        self.assertEqual(self.chat._history(self.state), [])
        self.assertEqual(len(result["state"]["hazards"]), 2)

    def test_direct_hazard_preempts_a_running_provider_and_discards_its_late_output(self):
        started = Event()
        errors = []
        class WaitingProvider:
            def complete_cancellable(self, messages, cancel_event):
                started.set()
                if not cancel_event.wait(2):
                    raise AssertionError("The urgent report did not cancel the old provider call")
                return answer("An obsolete answer.", facts=[fact("make", "Toyota")])
        self.chat = ChatService(self.store, WaitingProvider())
        payload = self.payload("My car is a Toyota", request_id="request-before-hazard")
        def work():
            try:
                self.chat.message(payload)
            except Exception as exc:
                errors.append(exc)
        worker = Thread(target=work)
        worker.start()
        try:
            self.assertTrue(started.wait(1))
            result = self.send("My brakes don't work", request_id="request-priority-hazard")
            self.assertEqual(result["mode"], "safety")
        finally:
            worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], RequestError)
        self.assertEqual(self.chat._history(self.state), [])

    def test_expired_hazard_request_retains_warning_without_mutating_a_replacement_case(self):
        now = [0.0]
        store = CaseStore(policy=SessionPolicy(idle_timeout=2, absolute_timeout=10), clock=lambda: now[0])
        self.addCleanup(store.close)
        state = store.create({})
        chat = ChatService(store, self.provider)
        now[0] = 3
        with self.assertRaises(RequestError) as caught:
            chat.message({"session": state["session"], "revision": state["revision"],
                          "generation": state["generation"], "request_id": "request-expired-hazard",
                          "text": "My brakes don't work", "component": "", "active": False})
        self.assertEqual(caught.exception.status, 410)
        self.assertIn("Do not continue", caught.exception.public()["error"])
        self.assertEqual(self.provider.messages, [])
        recovered = store.create({"previous_session": state["session"], "recover": True})
        self.assertFalse(recovered["urgent"])
        self.assertEqual(recovered["hazards"], [])
        self.assertIn("does not resolve", recovered["recovery"]["message"])


if __name__ == "__main__":
    unittest.main()
