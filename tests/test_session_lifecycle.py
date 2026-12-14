"""Synthetic regressions for bounded session retention and explicit recovery."""
from datetime import datetime, timedelta, timezone
import http.client
import json
from threading import Barrier, Event, Thread
import unittest

from mechiq.makai_api import CaseStore, RequestError
from mechiq.makai_web import MakaiServer
from mechiq.mech_chat import ChatService
from mechiq.safety import SafetyFlag
from mechiq.session_lifecycle import SessionPolicy


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds

    def utcnow(self):
        return datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=self.now)


def action(store, state, kind="read", key="", value="", **overrides):
    return store.action({"session": state["session"], "revision": state["revision"],
                         "generation": state["generation"], "kind": kind,
                         "question_id": key, "value": value, **overrides})


class SessionLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.policy = SessionPolicy(idle_timeout=10, absolute_timeout=25,
                                    recovery_timeout=30, max_sessions=2, max_recoveries=2)
        self.store = CaseStore(policy=self.policy, clock=self.clock, utcnow=self.clock.utcnow)
        self.addCleanup(self.store.close)
        self.state = self.store.create({})

    def assert_error(self, code, operation, status=None):
        with self.assertRaises(RequestError) as caught:
            operation()
        self.assertEqual(caught.exception.code, code)
        if status is not None:
            self.assertEqual(caught.exception.status, status)
        return caught.exception

    def test_idle_activity_cannot_extend_absolute_lifetime(self):
        for _ in range(2):
            self.clock.advance(9)
            self.assertEqual(action(self.store, self.state)["session"], self.state["session"])
        self.clock.advance(7)
        error = self.assert_error("session_expired", lambda: action(self.store, self.state), 410)
        self.assertTrue(error.recoverable)
        self.assertEqual(len(self.store._cases), 0)

    def test_capacity_is_reclaimed_automatically_by_next_request(self):
        self.store.create({})
        self.assert_error("session_capacity", lambda: self.store.create({}), 503)
        self.clock.advance(10)
        fresh = self.store.create({})
        self.assertNotEqual(fresh["session"], self.state["session"])
        self.assertEqual(len(self.store._cases), 1)
        self.assertEqual(len(self.store._retired), 2)

    def test_expiry_cancels_registered_work_and_rejects_stale_actions(self):
        cancelled = Event()
        notifications = []
        self.store.add_retirement_listener(lambda *args: notifications.append(args))
        with self.store.guard(self.state["session"], 0):
            self.store.register_operation(self.state["session"], 0, cancelled)
        self.clock.advance(10)
        self.assertEqual(self.store.cleanup(), 1)
        self.assertTrue(cancelled.is_set())
        self.assertEqual(notifications, [(self.state["session"], 0, "expired")])
        self.assert_error("session_expired", lambda: action(self.store, self.state, "hazard", "braking_loss", "present"))
        self.assertEqual(self.store._operations, {})

    def test_recovery_preserves_original_ledger_and_vehicle_but_no_old_screening(self):
        vehicle = {"make": "Example", "model": "Synthetic", "model_year": "2020"}
        self.state = self.store.update_vehicle(self.state["session"], 0, vehicle)
        self.state = action(self.store, self.state, "answer", "parked", "yes")
        self.state = self.store.report_hazards(self.state["session"], 0, tuple(SafetyFlag),
                                              vehicle=vehicle, revision=self.state["revision"])
        reports = self.state["hazards"]
        self.clock.advance(10)
        recovered = self.store.create({"previous_session": self.state["session"], "recover": True})
        self.assertNotEqual(recovered["session"], self.state["session"])
        self.assertEqual(recovered["case_id"], self.state["case_id"])
        self.assertEqual(recovered["hazards"], reports)
        self.assertEqual(recovered["reported_vehicle"], vehicle)
        self.assertNotIn("parked", recovered["answers"])
        self.assertEqual(set(recovered["answers"]), {flag.value for flag in SafetyFlag})
        self.assertEqual(recovered["recovery"]["status"], "recovered")
        self.assertEqual(recovered["generation"], 1)
        self.assertTrue(recovered["urgent"])
        self.assert_error("session_retired", lambda: action(self.store, self.state))
        self.assert_error("session_retired", lambda: self.store.create({"previous_session": self.state["session"], "recover": True}))

    def test_nonurgent_recovery_requires_fresh_parking_and_safety(self):
        self.state = action(self.store, self.state, "answer", "parked", "yes")
        self.state = action(self.store, self.state, "answer", "fire_or_smoke", "absent")
        self.clock.advance(10)
        recovered = self.store.create({"previous_session": self.state["session"], "recover": True})
        self.assertEqual(recovered["answers"], {})
        self.assertEqual(recovered["question"]["id"], "parked")
        self.assertEqual(recovered["recovery"]["status"], "recovered")

    def test_checkpoint_eviction_and_retention_report_unavailable_explicitly(self):
        first = self.state
        self.clock.advance(10)
        second = self.store.create({})
        self.clock.advance(10)
        third = self.store.create({})
        self.clock.advance(10)
        self.store.cleanup()
        self.assertEqual(len(self.store._retired), 2)
        self.assert_error("session_unavailable", lambda: self.store.create({"previous_session": first["session"], "recover": True}))
        self.assert_error("session_expired", lambda: action(self.store, second))
        self.clock.advance(30)
        self.store.cleanup()
        self.assertEqual(self.store._retired, {})
        error = self.assert_error("session_unavailable", lambda: action(self.store, third), 410)
        self.assertFalse(error.recoverable)
        self.assertIn("does not resolve", str(error))

    def test_restart_requires_acknowledgement_and_creates_new_report_provenance(self):
        original = action(self.store, self.state, "hazard", "braking_loss", "present")
        restarted = CaseStore(clock=self.clock, utcnow=self.clock.utcnow)
        self.addCleanup(restarted.close)
        for payload in ({"previous_session": original["session"]},
                        {"previous_session": original["session"], "recover": True}):
            with self.assertRaises(RequestError) as caught:
                restarted.create(payload)
            self.assertEqual(caught.exception.code, "session_unavailable")
        self.assertEqual(len(restarted._cases), 0)
        self.clock.advance(1)
        recovered = restarted.create({"previous_session": original["session"],
                                      "acknowledge_history_loss": True,
                                      "reported_hazards": ["braking_loss"],
                                      "vehicle": {"make": "Example"}})
        self.assertNotEqual(recovered["case_id"], original["case_id"])
        self.assertTrue(recovered["urgent"])
        self.assertEqual(recovered["recovery"]["status"], "history_unavailable")
        report = recovered["hazards"][0]
        self.assertEqual(report["channel"], "recovery_report")
        self.assertEqual(report["source"], "user_report")
        self.assertIsNone(report["observed_at"])
        self.assertNotEqual(report["received_at"], original["hazards"][0]["received_at"])
        rotated = restarted.create({"previous_session": recovered["session"]})
        self.assertEqual(rotated["hazards"], recovered["hazards"])
        self.assertEqual(rotated["recovery"], recovered["recovery"])

    def test_history_loss_cannot_clear_a_recoverable_hazard_or_accept_fake_history(self):
        state = action(self.store, self.state, "hazard", "braking_loss", "present")
        self.clock.advance(10)
        payload = {"previous_session": state["session"], "acknowledge_history_loss": True,
                   "reported_hazards": [], "vehicle": {}}
        self.assert_error("session_expired", lambda: self.store.create(payload))
        for invalid in (
                {**payload, "previous_session": "b" * 48, "reported_hazards": ["absent"]},
                {**payload, "previous_session": "b" * 48, "reported_hazards": ["braking_loss", "braking_loss"]},
                {**payload, "previous_session": "b" * 48, "received_at": "2020-01-01"},
                {**payload, "previous_session": "b" * 48, "vehicle": {"vin": "synthetic"}},
                {**payload, "previous_session": "b" * 48, "vehicle": {"model_year": "20x0"}}):
            with self.subTest(invalid=invalid), self.assertRaises(RequestError):
                self.store.create(invalid)
        recovered = self.store.create({"previous_session": state["session"], "recover": True})
        self.assertEqual(recovered["hazards"], state["hazards"])

    def test_rotation_retry_is_idempotent_without_reactivating_old_token(self):
        payload = {"previous_session": self.state["session"], "request_id": "synthetic-rotate-1"}
        rotated = self.store.create(payload)
        repeated = self.store.create(dict(payload))
        self.assertEqual(repeated, rotated)
        self.assertEqual(len(self.store._cases), 1)
        self.assert_error("session_retired", lambda: action(self.store, self.state))
        self.assert_error("session_retired", lambda: self.store.create({**payload, "request_id": "synthetic-rotate-other"}))
        self.assert_error("request_conflict", lambda: self.store.create({**payload, "recover": True}), 409)
        reset = action(self.store, rotated, "reset")
        self.assertGreater(reset["generation"], rotated["generation"])
        self.assert_error("session_retired", lambda: self.store.create(payload))

    def test_lost_transition_receipt_can_handoff_its_expired_successor(self):
        original = action(self.store, self.state, "hazard", "braking_loss", "present")
        payload = {"previous_session": original["session"], "request_id": "synthetic-lost-receipt"}
        unseen = self.store.create(payload)
        self.clock.advance(10)
        handoff = self.store.create(payload)
        self.assertEqual(set(handoff), {"transition"})
        self.assertEqual(handoff["transition"]["status"], "session_expired")
        self.assertTrue(handoff["transition"]["recoverable"])
        self.assertEqual(handoff["transition"]["previous_session"], unseen["session"])
        self.assertEqual(len(self.store._cases), 0)
        recovered = self.store.create({"previous_session": unseen["session"], "recover": True})
        self.assertEqual(recovered["hazards"], original["hazards"])
        self.assertEqual(recovered["case_id"], original["case_id"])
        self.assert_error("session_retired", lambda: self.store.create(payload))

    def test_recovery_and_history_acknowledgement_retries_do_not_duplicate_cases(self):
        self.clock.advance(10)
        payload = {"previous_session": self.state["session"], "recover": True,
                   "request_id": "synthetic-recover-1"}
        recovered = self.store.create(payload)
        self.assertEqual(self.store.create(payload), recovered)
        acknowledgement = {"previous_session": "b" * 48, "acknowledge_history_loss": True,
                           "reported_hazards": ["overheating_warning"], "request_id": "synthetic-ack-1"}
        fresh = self.store.create(acknowledgement)
        self.assertEqual(self.store.create(acknowledgement), fresh)
        self.assertEqual(len(self.store._cases), 2)
        self.assertLessEqual(len(self.store._retired), self.policy.max_recoveries)

    def test_generation_checks_precede_positive_hazard_priority(self):
        old = self.state
        current = action(self.store, old, "reset")
        self.assert_error("stale_generation", lambda: action(self.store, old, "hazard", "braking_loss", "present"))
        self.assert_error("stale_generation", lambda: self.store.report_hazards(old["session"], 0, (SafetyFlag.BRAKING_LOSS,)))
        self.assertFalse(action(self.store, current)["urgent"])
        accepted = action(self.store, current, "hazard", "braking_loss", "present", revision=0)
        self.assertTrue(accepted["urgent"])

    def test_changed_nonurgent_vehicle_drops_obsolete_answers(self):
        first = {"make": "Example", "model": "First", "model_year": "2020"}
        second = {"make": "Example", "model": "Second", "model_year": "2021"}
        state = self.store.update_vehicle(self.state["session"], 0, first)
        state = action(self.store, state, "answer", "parked", "yes")
        changed = self.store.update_vehicle(state["session"], 0, second, expected_revision=state["revision"])
        self.assertEqual(changed["generation"], state["generation"])
        self.assertEqual(changed["revision"], state["revision"] + 1)
        self.assertEqual(changed["answers"], {})
        self.assertEqual(changed["reported_vehicle"], second)
        self.assertIn("recorded", changed["context_notice"])

    def test_urgent_case_rejects_vehicle_switch_clear_and_stale_reassociation(self):
        first = {"make": "Example", "model": "First", "model_year": "2020", "engine": "2.0L"}
        state = self.store.report_hazards(self.state["session"], 0, (SafetyFlag.BRAKING_LOSS,), vehicle=first)
        for conflicting in ({}, {"model": "Second"}, {"engine": "3.0L"},
                            {"make": ""}, {"model": "unknown"}):
            with self.subTest(conflicting=conflicting):
                self.assert_error("vehicle_context_locked", lambda: self.store.update_vehicle(
                    state["session"], 0, conflicting), 409)
                self.assert_error("vehicle_context_locked", lambda: self.store.report_hazards(
                    state["session"], 0, (SafetyFlag.BRAKING_LOSS,), vehicle=conflicting, revision=0), 409)
        current = action(self.store, state)
        self.assertEqual(current["reported_vehicle"], first)
        self.assertEqual(current["hazards"], state["hazards"])
        self.assertEqual(current["revision"], state["revision"])
        filled = self.store.update_vehicle(state["session"], 0, {"make": "Example", "market": "Synthetic market"})
        self.assertEqual(filled["revision"], state["revision"] + 1)
        self.assertEqual(filled["hazards"], state["hazards"])
        self.assertNotIn("market", filled["hazards"][0]["vehicle_context"])

    def test_explicit_clear_discards_context_and_repeated_clear_is_a_noop(self):
        state = self.store.update_vehicle(self.state["session"], 0, {"make": "Example", "model": "First"})
        state = action(self.store, state, "answer", "parked", "yes")
        cleared = self.store.update_vehicle(state["session"], 0, {})
        self.assertEqual(cleared["reported_vehicle"], {})
        self.assertEqual(cleared["answers"], {})
        self.assertGreater(cleared["revision"], state["revision"])
        self.assertEqual(self.store.update_vehicle(state["session"], 0, {}), cleared)

    def test_stale_first_hazard_cannot_join_a_different_vehicle_case(self):
        first = {"make": "Example", "model": "First"}
        second = {"make": "Example", "model": "Second"}
        old = self.store.update_vehicle(self.state["session"], 0, first)
        current = self.store.update_vehicle(old["session"], 0, second)
        self.assert_error("vehicle_context_locked", lambda: self.store.report_hazards(
            old["session"], 0, (SafetyFlag.BRAKING_LOSS,), vehicle=first,
            revision=old["revision"]), 409)
        unchanged = action(self.store, current)
        self.assertEqual(unchanged["reported_vehicle"], second)
        self.assertEqual(unchanged["hazards"], [])
        same_vehicle = self.store.report_hazards(old["session"], 0, (SafetyFlag.BRAKING_LOSS,),
                                                 vehicle=second, revision=old["revision"])
        self.assertEqual(same_vehicle["hazards"][0]["vehicle_context"], second)

    def test_guided_correction_discards_dependent_vehicle_projection_and_old_draft(self):
        draft = {"make": "Synthetic A", "model": "First", "model_year": "2015"}
        state = self.store.update_vehicle(self.state["session"], 0, draft)
        answers = [("parked", "yes")] + [(flag.value, "absent") for flag in SafetyFlag]
        answers += [("make", "Synthetic A"), ("model", "First"), ("model_year", "2015"),
                    ("market", "Synthetic market"), ("powertrain", "gasoline"), ("engine", "2.0L"),
                    ("transmission", "automatic"), ("mileage", "90000 km")]
        for key, value in answers:
            state = action(self.store, state, "answer", key, value)
        corrected = action(self.store, state, "correct", "make", "Synthetic B")
        self.assertEqual(corrected["reported_vehicle"], {"make": "Synthetic B"})
        self.assertNotIn("engine", corrected["answers"])
        repeated_draft = self.store.update_vehicle(state["session"], 0, draft)
        self.assertEqual(repeated_draft["reported_vehicle"], {"make": "Synthetic B"})
        self.assertEqual(repeated_draft["revision"], corrected["revision"])

    def test_adding_reported_vehicle_details_changes_revision(self):
        first = self.store.update_vehicle(self.state["session"], 0, {"make": "Example"})
        second = self.store.update_vehicle(first["session"], 0, {"make": "Example", "model": "First"})
        self.assertGreater(first["revision"], self.state["revision"])
        self.assertEqual(second["revision"], first["revision"] + 1)

    def test_hazard_action_atomically_associates_pending_vehicle_selection(self):
        first = {"make": "Example", "model": "First"}
        second = {"make": "Example", "model": "Second"}
        state = self.store.update_vehicle(self.state["session"], 0, first)
        state = action(self.store, state, "answer", "parked", "yes")
        reported = action(self.store, state, "hazard", "braking_loss", "present", vehicle=second)
        self.assertEqual(reported["reported_vehicle"], second)
        self.assertEqual(reported["hazards"][0]["vehicle_context"], second)
        self.assertEqual(reported["hazards"][0]["channel"], "explicit_report")
        self.assertEqual(reported["answers"], {"braking_loss": "present"})
        self.assertEqual(reported["case_id"], state["case_id"])
        self.assertGreater(reported["revision"], state["revision"])

    def test_hazard_action_vehicle_conflicts_and_stale_generations_do_not_mutate(self):
        first = {"make": "Example", "model": "First"}
        second = {"make": "Example", "model": "Second"}
        reported = action(self.store, self.state, "hazard", "braking_loss", "present", vehicle=first)
        self.assert_error("vehicle_context_locked", lambda: action(
            self.store, reported, "hazard", "braking_loss", "present", vehicle=second), 409)
        self.assertEqual(action(self.store, reported), reported)
        other = self.store.create({})
        current = action(self.store, other, "reset")
        self.assert_error("stale_generation", lambda: action(
            self.store, other, "hazard", "braking_loss", "present", vehicle=second), 409)
        self.assertEqual(action(self.store, current)["hazards"], [])
        self.assertEqual(action(self.store, current)["reported_vehicle"], {})

    def test_action_vehicle_field_is_strict_and_only_valid_for_explicit_hazards(self):
        for vehicle in (None, [], "Example", {"vin": "synthetic"}, {"model_year": "20x0"},
                        {"make": "invalid\x00value"}):
            with self.subTest(vehicle=vehicle), self.assertRaises(RequestError):
                action(self.store, self.state, "hazard", "braking_loss", "present", vehicle=vehicle)
        for kind, key, value in (("read", "", ""), ("reset", "", ""), ("resume", "", ""),
                                 ("answer", "parked", "yes"), ("correct", "make", "Example")):
            with self.subTest(kind=kind), self.assertRaises(RequestError):
                action(self.store, self.state, kind, key, value, vehicle={"make": "Example"})
        self.assertEqual(action(self.store, self.state), self.state)

    def test_compound_and_concurrent_reports_preserve_every_distinct_hazard_once(self):
        barrier = Barrier(len(SafetyFlag))
        errors = []
        def report(flag):
            try:
                barrier.wait(timeout=2)
                action(self.store, self.state, "hazard", flag.value, "present")
            except Exception as exc:
                errors.append(exc)
        workers = [Thread(target=report, args=(flag,)) for flag in SafetyFlag]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(2)
            self.assertFalse(worker.is_alive())
        self.assertEqual(errors, [])
        current = action(self.store, self.state)
        self.assertEqual({report["flag"] for report in current["hazards"]}, {flag.value for flag in SafetyFlag})
        self.clock.advance(1)
        repeated = self.store.report_hazards(current["session"], 0, tuple(SafetyFlag))
        self.assertEqual(repeated, current)

    def test_full_ordinary_history_still_accepts_all_distinct_urgent_reports(self):
        state = action(self.store, self.state, "answer", "parked", "yes")
        for _ in range(126):
            state = action(self.store, state, "resume")
        with self.assertRaises(RequestError):
            action(self.store, state, "resume")
        for flag in SafetyFlag:
            state = action(self.store, state, "hazard", flag.value, "present")
        self.assertEqual(len(state["hazards"]), len(SafetyFlag))
        self.assertTrue(all(state["answers"][flag.value] == "present" for flag in SafetyFlag))

    def test_nested_retirement_callbacks_run_after_outermost_store_guard(self):
        received = []
        case_token = self.state["session"]
        def listener(*notification):
            # A different thread can acquire the store lock during a callback.
            entered = Event()
            def access():
                self.store.cleanup()
                entered.set()
            worker = Thread(target=access)
            worker.start()
            self.assertTrue(entered.wait(1), "Listener was invoked while the store lock was held")
            worker.join(1)
            received.append(notification)
        self.store.add_retirement_listener(listener)
        with self.store.guard(case_token, 0):
            self.store.create({"previous_session": case_token})
            self.assertEqual(received, [])
        self.assertEqual(received, [(case_token, 0, "replaced")])

    def test_close_cancels_all_operations_and_prevents_late_commits(self):
        cancelled = Event()
        with self.store.guard(self.state["session"], 0):
            self.store.register_operation(self.state["session"], 0, cancelled)
        self.store.close()
        self.assertTrue(cancelled.is_set())
        self.assertEqual(self.store._cases, {})
        self.assertEqual(self.store._retired, {})
        self.assert_error("server_shutting_down", lambda: self.store.create({}), 503)
        self.assert_error("server_shutting_down", lambda: action(self.store, self.state), 503)
        self.store.close()


class SessionPolicyTests(unittest.TestCase):
    def test_configuration_rejects_nonfinite_unbounded_and_boolean_values(self):
        for key in ("idle_timeout", "absolute_timeout", "recovery_timeout"):
            for value in (0, -1, True, float("nan"), float("inf"), 604801, "30"):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    SessionPolicy(**{key: value})
        for key, maximum in (("max_sessions", 256), ("max_recoveries", 1024)):
            for value in (0, -1, True, 1.5, maximum + 1):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    SessionPolicy(**{key: value})


class SessionChatLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.store = CaseStore(policy=SessionPolicy(idle_timeout=10), clock=self.clock)
        self.addCleanup(self.store.close)
        self.state = self.store.create({})

    def payload(self, state=None, request_id="synthetic-lifecycle-1", text="Explain an engine"):
        state = state or self.state
        return {"session": state["session"], "generation": state["generation"],
                "revision": state["revision"], "request_id": request_id,
                "text": text, "component": "", "active": False}

    def start_message(self, chat, payload):
        results, errors = [], []
        def send():
            try:
                results.append(chat.message(payload))
            except Exception as exc:
                errors.append(exc)
        worker = Thread(target=send)
        worker.start()
        return worker, results, errors

    def test_expiry_interrupts_cancellable_mock_and_clears_chat_memory(self):
        started, observed_cancellation = Event(), Event()
        class MockProvider:
            def complete_cancellable(self, messages, cancelled):
                started.set()
                if not cancelled.wait(2):
                    raise AssertionError("Expired request was not cancelled")
                observed_cancellation.set()
                return {"intent": "education", "reply": "Synthetic late response.", "facts": []}
        chat = ChatService(self.store, MockProvider())
        worker, results, errors = self.start_message(chat, self.payload())
        self.assertTrue(started.wait(1))
        self.clock.advance(10)
        self.store.cleanup()
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertTrue(observed_cancellation.is_set())
        self.assertEqual(results, [])
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], RequestError)
        self.assertEqual(errors[0].code, "session_expired")
        self.assertNotIn(self.state["session"], chat._memory)

    def test_server_close_cancels_model_and_refuses_late_completion(self):
        started, observed_cancellation = Event(), Event()
        class MockProvider:
            def complete_cancellable(self, messages, cancelled):
                started.set()
                if not cancelled.wait(2):
                    raise AssertionError("Shutdown did not cancel the model")
                observed_cancellation.set()
                return {"intent": "education", "reply": "Synthetic late response.", "facts": []}
        server = MakaiServer(0, store=self.store, provider=MockProvider())
        self.addCleanup(server.server_close)
        worker, results, errors = self.start_message(server.chat, self.payload())
        self.assertTrue(started.wait(1))
        server.server_close()
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertTrue(observed_cancellation.is_set())
        self.assertEqual(results, [])
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], RequestError)
        self.assertEqual(errors[0].code, "server_shutting_down")
        self.assertEqual(server.chat._memory, {})

    def test_reset_between_initial_read_and_hazard_write_rejects_old_generation(self):
        read_done, resume = Event(), Event()
        self.addCleanup(resume.set)
        class GatedReadChat(ChatService):
            gated = False
            def _action(self, token, revision, kind="read", key="", value=""):
                state = super()._action(token, revision, kind, key, value)
                if not self.gated and kind == "read":
                    self.gated = True
                    read_done.set()
                    if not resume.wait(2):
                        raise AssertionError("Test did not release the initial read")
                return state
        chat = GatedReadChat(self.store)
        worker, results, errors = self.start_message(chat, self.payload(text="My brakes don't work"))
        self.assertTrue(read_done.wait(1))
        current = action(self.store, self.state, "reset")
        resume.set()
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(results, [])
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], RequestError)
        self.assertEqual(errors[0].code, "stale_generation")
        self.assertEqual(action(self.store, current)["hazards"], [])

    def test_old_begin_cannot_replace_or_cancel_new_generation_memory(self):
        begin_done, resume, started, release = Event(), Event(), Event(), Event()
        self.addCleanup(resume.set)
        self.addCleanup(release.set)
        cancellation = []
        class MockProvider:
            def complete_cancellable(self, messages, cancelled):
                cancellation.append(cancelled)
                started.set()
                if not release.wait(2):
                    raise AssertionError("Test did not release the newer request")
                return {"intent": "education", "reply": "Synthetic newer response.", "facts": []}
        class GatedBeginChat(ChatService):
            def _begin(self, state, payload, request_id, urgent_report=False):
                if request_id == "synthetic-old-request":
                    begin_done.set()
                    if not resume.wait(2):
                        raise AssertionError("Test did not release the older begin")
                return super()._begin(state, payload, request_id, urgent_report=urgent_report)
        chat = GatedBeginChat(self.store, MockProvider())
        old_worker, old_results, old_errors = self.start_message(
            chat, self.payload(request_id="synthetic-old-request"))
        self.assertTrue(begin_done.wait(1))
        current = action(self.store, self.state, "reset")
        new_worker, new_results, new_errors = self.start_message(
            chat, self.payload(current, request_id="synthetic-new-request"))
        self.assertTrue(started.wait(1))
        resume.set()
        old_worker.join(2)
        self.assertFalse(old_worker.is_alive())
        self.assertFalse(cancellation[0].is_set())
        release.set()
        new_worker.join(2)
        self.assertFalse(new_worker.is_alive())
        self.assertEqual(old_results, [])
        self.assertEqual(len(old_errors), 1)
        self.assertIsInstance(old_errors[0], RequestError)
        self.assertEqual(old_errors[0].code, "stale_generation")
        self.assertEqual(new_errors, [])
        self.assertEqual(len(new_results), 1)
        self.assertEqual(new_results[0]["state"]["generation"], current["generation"])
        self.assertEqual(len(chat._history(current)), 2)


class SessionHTTPTests(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.store = CaseStore(policy=SessionPolicy(idle_timeout=10), clock=self.clock)
        self.server = MakaiServer(0, store=self.store)
        self.worker = Thread(target=lambda: self.server.serve_forever(poll_interval=0.01), daemon=True)
        self.worker.start()
        self.addCleanup(self.stop_server)

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.worker.join(2)

    def request(self, path, payload, origin=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=2)
        try:
            connection.request("POST", path, json.dumps(payload),
                               {"Content-Type": "application/json", "Origin": origin or "http://" + self.server.host})
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def test_real_http_expiry_recovery_and_same_origin_boundary(self):
        status, state = self.request("/api/session", {})
        self.assertEqual(status, 200)
        self.clock.advance(10)
        status, expired = self.request("/api/action", {"session": state["session"], "revision": 0,
                                                       "kind": "read", "question_id": "", "value": ""})
        self.assertEqual(status, 410)
        self.assertEqual(expired["code"], "session_expired")
        self.assertTrue(expired["recoverable"])
        payload = {"previous_session": state["session"], "recover": True}
        self.assertEqual(self.request("/api/session", payload, origin="https://untrusted.example")[0], 403)
        status, recovered = self.request("/api/session", payload)
        self.assertEqual(status, 200)
        self.assertEqual(recovered["case_id"], state["case_id"])
        self.assertEqual(recovered["recovery"]["status"], "recovered")

    def test_idle_server_reaps_without_another_http_request(self):
        _, state = self.request("/api/session", {})
        retired = Event()
        self.store.add_retirement_listener(lambda *args: retired.set())
        self.clock.advance(10)
        self.assertTrue(retired.wait(1), "serve_forever did not run automatic cleanup")
        self.assertNotIn(state["session"], self.store._cases)

    def test_real_http_hazard_accepts_atomic_vehicle_context_and_rejects_other_actions(self):
        _, state = self.request("/api/session", {})
        vehicle = {"make": "Example", "model": "Pending garage selection"}
        payload = {"session": state["session"], "revision": state["revision"],
                   "generation": state["generation"], "kind": "hazard",
                   "question_id": "braking_loss", "value": "present", "vehicle": vehicle}
        status, reported = self.request("/api/action", payload)
        self.assertEqual(status, 200)
        self.assertEqual(reported["hazards"][0]["vehicle_context"], vehicle)
        self.assertEqual(reported["reported_vehicle"], vehicle)
        status, _ = self.request("/api/action", {**payload, "kind": "read", "question_id": "", "value": ""})
        self.assertEqual(status, 400)
