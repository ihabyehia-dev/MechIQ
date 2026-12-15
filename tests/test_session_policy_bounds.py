"""Regression tests for finite, bounded session timeout configuration."""
import unittest

from mechiq.session_lifecycle import SessionPolicy, SessionTimes


class SessionPolicyBoundsTests(unittest.TestCase):
    def test_unrepresentably_large_integer_timeouts_are_validation_errors(self):
        for key in ("idle_timeout", "absolute_timeout", "recovery_timeout"):
            for value in (10**400, -(10**400)):
                with self.subTest(key=key, negative=value < 0):
                    with self.assertRaisesRegex(ValueError, key):
                        SessionPolicy(**{key: value})

    def test_finite_timeout_boundaries_preserve_behavior(self):
        for key in ("idle_timeout", "absolute_timeout", "recovery_timeout"):
            for value in (0.5, 1, 604800, 604800.0):
                with self.subTest(key=key, value=value):
                    self.assertEqual(getattr(SessionPolicy(**{key: value}), key), value)
            for value in (False, 0, -1, float("nan"), float("inf"),
                          float("-inf"), 604801, "30", None):
                with self.subTest(key=key, value=value):
                    with self.assertRaisesRegex(ValueError, key):
                        SessionPolicy(**{key: value})

    def test_expiration_at_exact_timeout(self):
        policy = SessionPolicy(idle_timeout=0.5, absolute_timeout=2)
        times = SessionTimes(created_at=10, last_active_at=11)
        self.assertFalse(times.expired(11.49, policy))
        self.assertTrue(times.expired(11.5, policy))
        refreshed = SessionTimes(created_at=10, last_active_at=11.9)
        self.assertTrue(refreshed.expired(12, policy))
