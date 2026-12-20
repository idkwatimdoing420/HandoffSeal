import unittest
from audit import audit

HEAD = "a" * 40


def result(outcome, commit=HEAD):
    return {"id": "unit", "commit": commit, "outcome": outcome}


class Evidence(unittest.TestCase):
    def check(self, *rows):
        return audit({"required": ["unit"], "results": list(rows)}, HEAD)["unit"]

    def test_duplicate_pass(self):
        self.assertEqual(self.check(result("pass"), result("pass")), "PASS")

    def test_stale_pass(self):
        self.assertEqual(self.check(result("pass", "b" * 40)), "STALE")

    def test_new_failure(self):
        self.assertEqual(self.check(result("pass", "b" * 40), result("fail")), "FAIL")

    def test_conflict_both_orders(self):
        for pair in [("pass", "fail"), ("fail", "pass")]:
            self.assertEqual(self.check(*map(result, pair)), "CONFLICT")

    def test_missing(self):
        self.assertEqual(self.check(), "MISSING")

    def test_skip(self):
        self.assertEqual(self.check(result("skip")), "SKIP")

    def test_unknown(self):
        with self.assertRaises(ValueError):
            self.check(result("green"))

    def test_empty_policy(self):
        with self.assertRaises(ValueError):
            audit({"required": [], "results": []}, HEAD)

    def test_short_hash(self):
        with self.assertRaises(ValueError):
            self.check(result("pass", "abc"))
