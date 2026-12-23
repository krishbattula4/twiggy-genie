"""Pure policy tests also runnable with stdlib unittest, without a DB or provider SDK."""

import os
import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from app.genie.eligibility import grant_current, policy_current

NOW = datetime(2026, 12, 22, 12, tzinfo=UTC)
VALID = {
    "AI_ENABLED": "true",
    "GEMINI_ADULT_ONLY_REVIEWED": "true",
    "GEMINI_BILLING_DISABLED": "true",
    "GEMINI_SERVER_REGION": "IN",
    "GEMINI_UNPAID_REVIEW_FROM": NOW.isoformat(),
    "GEMINI_UNPAID_REVIEW_UNTIL": (NOW + timedelta(days=1)).isoformat(),
}


class UnpaidPolicyTests(unittest.TestCase):
    def test_unknown_disabled_expired_and_unreviewed_stay_local(self):
        with patch.dict(os.environ, VALID, clear=True):
            self.assertTrue(policy_current(NOW))
            for key in VALID:
                with self.subTest(missing=key), patch.dict(os.environ, {key: ""}):
                    self.assertFalse(policy_current(NOW))
            for date in [
                "bad",
                NOW.isoformat(),
                "2026-12-23",
                (NOW + timedelta(days=31)).isoformat(),
            ]:
                with (
                    self.subTest(date=date),
                    patch.dict(os.environ, {"GEMINI_UNPAID_REVIEW_UNTIL": date}),
                ):
                    self.assertFalse(policy_current(NOW))
            for region in ["GB", "CH", "DE", "XX", "", "in"]:
                with (
                    self.subTest(region=region),
                    patch.dict(os.environ, {"GEMINI_SERVER_REGION": region}),
                ):
                    self.assertFalse(policy_current(NOW))
            for region in ["SG", "US"]:
                with (
                    self.subTest(region=region),
                    patch.dict(os.environ, {"GEMINI_SERVER_REGION": region}),
                ):
                    self.assertTrue(policy_current(NOW))

    def test_age_region_and_informed_unpaid_consent_are_independent(self):
        values = dict(
            adult_verified=True,
            country="IN",
            unpaid_consent=True,
            verified_at=NOW,
            expires_at=NOW + timedelta(hours=1),
        )
        self.assertTrue(grant_current(SimpleNamespace(**values), NOW))
        self.assertFalse(grant_current(None, NOW))
        cases = [
            {"verified_at": NOW + timedelta(seconds=1)},
            {"verified_at": NOW - timedelta(days=1)},
            {"adult_verified": False},
            {"adult_verified": None},
            {"adult_verified": 1},
            {"unpaid_consent": False},
            {"unpaid_consent": None},
            {"country": "GB"},
            {"country": "CH"},
            {"country": "DE"},
            {"country": "XX"},
            {"country": ""},
            {"expires_at": NOW},
            {"expires_at": NOW.replace(tzinfo=None)},
            {"expires_at": NOW + timedelta(days=31)},
            {"expires_at": NOW + timedelta(hours=2)},
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                self.assertFalse(grant_current(SimpleNamespace(**(values | changes)), NOW))


if __name__ == "__main__":
    unittest.main()
