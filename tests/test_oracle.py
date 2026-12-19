"""The acceptance oracle: 66 wire cases prepared before implementation by a second AI provider.

Each case is sent as raw bytes to a real server child process. The complete
decoded reply list, the complete audit list and the exit status are compared
with the frozen expectations, with typed identity, so 1 and true never match.
The oracle file is checked against its recorded digest before any case runs.
"""

import hashlib
import json
import os
import unittest

from support import REPO_ROOT, canonical, run_server

ORACLE = os.path.join(REPO_ROOT, "tests", "oracle", "acceptance-oracle-v1.0.json")
ORACLE_SHA256 = "3f91e07cef70cbf86ffd2f225f7869b36330d24671fedb9b1287a1f4d2cd5380"


def load_cases():
    with open(ORACLE, "rb") as handle:
        raw = handle.read()
    if hashlib.sha256(raw).hexdigest() != ORACLE_SHA256:
        raise AssertionError("oracle digest changed")
    return json.loads(raw)["cases"]


def wire_bytes(case):
    data = b""
    for item in case["frames"]:
        data += bytes.fromhex(item["hex"]) if "hex" in item else item["text"].encode("utf-8")
        data += b"\n" if item["lf"] else b""
    return data


class AcceptanceOracle(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.cases = load_cases()

    def test_case_totals(self):
        self.assertEqual(len(self.cases), 66)
        self.assertEqual(sum(len(case["responses"]) for case in self.cases), 134)
        self.assertEqual(sum(len(case["audit"]) for case in self.cases), 36)

    def test_every_case_on_a_real_child(self):
        for case in self.cases:
            with self.subTest(case=case["id"]):
                code, replies, audit, _out, _err = run_server(wire_bytes(case), case["profile"])
                self.assertEqual(code, case["exit"])
                self.assertEqual(canonical(replies), canonical(case["responses"]))
                self.assertEqual(canonical(audit), canonical(case["audit"]))


if __name__ == "__main__":
    unittest.main()
