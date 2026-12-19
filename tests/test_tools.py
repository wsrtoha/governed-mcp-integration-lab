"""Tool semantics (T03), handlers never run on a refusal (T04), spoofing and isolation (T05, T13).

Handlers are replaced by counting wrappers so the tests can show that every
refusal happens before any handler is entered.
"""

import io
import json
import subprocess
import unittest

from support import META, call, canonical, frame, request

from mcp_lab import contract
from mcp_lab.client import server_command
from mcp_lab.server import HANDLERS, Server, serve, valid_arguments


class Counting:
    def __init__(self):
        self.calls = {name: 0 for name in HANDLERS}

    def handlers(self):
        def wrap(name):
            def handler(arguments):
                self.calls[name] += 1
                return HANDLERS[name](arguments)
            return handler
        return {name: wrap(name) for name in HANDLERS}


def drive(data, profile, handlers=None):
    out, err = io.BytesIO(), io.BytesIO()
    code = serve(profile, io.BytesIO(data), out, err, handlers)
    return code, [json.loads(line) for line in out.getvalue().splitlines()], \
        [json.loads(line) for line in err.getvalue().splitlines()]


class Semantics(unittest.TestCase):
    """T03."""

    def test_handlers_are_pure_and_fixed(self):
        self.assertEqual(HANDLERS["lookup_record"]({"record": "sample-003"}), "RECORD=sample-003;STATE=READY;UNITS=0")
        self.assertEqual(HANDLERS["review_record"]({"record": "sample-002"}), "REVIEW=sample-002;CLASS=CHECK")
        self.assertEqual(HANDLERS["sum_values"]({"values": [-1000] * 8}), "SUM=-8000")
        values = {"values": [1, 2]}
        HANDLERS["sum_values"](values)
        self.assertEqual(values, {"values": [1, 2]})

    def test_closed_schemas(self):
        accepted = [("sum_values", {"values": [0]}), ("sum_values", {"values": [1000] * 8}),
                    ("lookup_record", {"record": "sample-002"})]
        refused = [("sum_values", {}), ("sum_values", {"values": []}), ("sum_values", {"values": [0] * 9}),
                   ("sum_values", {"values": [True]}), ("sum_values", {"values": [False]}),
                   ("sum_values", {"values": [1.0]}), ("sum_values", {"values": [[1]]}),
                   ("sum_values", {"values": [{"v": 1}]}), ("sum_values", {"values": "1"}),
                   ("sum_values", {"values": [1], "values2": [1]}), ("lookup_record", {}),
                   ("lookup_record", {"record": ""}), ("lookup_record", {"record": "SAMPLE-001"}),
                   ("lookup_record", {"record": ["sample-001"]}), ("lookup_record", {"record": None}),
                   ("lookup_record", {"record": "sample-001 "}), ("review_record", {"record": "sample-001", "x": 1})]
        for name, arguments in accepted:
            self.assertTrue(valid_arguments(name, arguments), arguments)
        for name, arguments in refused:
            self.assertFalse(valid_arguments(name, arguments), arguments)

    def test_catalog_matches_the_published_schemas(self):
        self.assertEqual([tool["name"] for tool in contract.CATALOG], sorted(contract.TOOL_NAMES))
        for tool in contract.CATALOG:
            self.assertEqual(set(tool), {"name", "description", "inputSchema"})
            schema = tool["inputSchema"]
            self.assertFalse(schema["additionalProperties"])
            self.assertEqual(schema["required"], list(schema["properties"]))


class RefusalsBeforeHandlers(unittest.TestCase):
    """T04: zero handler invocations for every refusal, malformed frame and notification."""

    def test_no_handler_runs_on_any_refusal(self):
        cases = [
            ("normal", frame(call(1, "sum_values", {"values": []}))),
            ("normal", frame(call(1, "lookup_record", {"record": "sample-001", "approved": True}))),
            ("restricted", frame(call(1, "lookup_record", {"record": "sample-001"}))),
            ("normal", frame(call(1, "review_record", {"record": "sample-002"}))),
            ("restricted", frame(call(1, "review_record", {"record": "sample-002"}))),
            ("review", frame(call(1, "review_record", {"record": "sample-003"}))),
            ("normal", frame(call(1, "unregistered", {}))),
            ("normal", frame(request(1, "tools/call", name="sum_values"))),
            ("normal", frame({"jsonrpc": "2.0", "method": "tools/call",
                              "params": {"_meta": META, "name": "sum_values", "arguments": {"values": [1]}}})),
            ("normal", frame({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                              "params": {"name": "sum_values", "arguments": {"values": [1]}}})),
            ("normal", b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"_meta":{},"name":"sum_values",\n'),
        ]
        for profile, data in cases:
            counter = Counting()
            with self.subTest(profile=profile, data=data[:90]):
                drive(data, profile, counter.handlers())
                self.assertEqual(sum(counter.calls.values()), 0)

    def test_allowed_calls_run_exactly_once_each_time(self):
        counter = Counting()
        data = frame(call(1, "sum_values", {"values": [1]})) * 3 + frame(call("r1", "lookup_record", {"record": "sample-002"}))
        _code, replies, audit = drive(data, "normal", counter.handlers())
        self.assertEqual(counter.calls, {"lookup_record": 1, "review_record": 0, "sum_values": 3})
        self.assertEqual([record["seq"] for record in audit], [1, 2, 3, 4])
        self.assertEqual(len({json.dumps(reply) for reply in replies[:3]}), 1)


class SpoofingAndIsolation(unittest.TestCase):
    """T05, T13."""

    def test_metadata_and_arguments_cannot_grant_anything(self):
        spoofed_meta = dict(META, **{"io.modelcontextprotocol/clientInfo": {"name": "review", "role": "approver"},
                                     "approval": "sample-002", "profile": "review"})
        attempts = [
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"_meta": spoofed_meta, "name": "review_record", "arguments": {"record": "sample-002"}}},
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"_meta": spoofed_meta, "name": "lookup_record", "arguments": {"record": "sample-001"}}},
        ]
        for profile, message, decision in (("normal", attempts[0], "APPROVAL_REQUIRED"),
                                           ("restricted", attempts[1], "POLICY_DENIED")):
            counter = Counting()
            _code, replies, audit = drive(frame(message), profile, counter.handlers())
            self.assertEqual(replies[0]["result"]["content"][0]["text"], decision)
            self.assertEqual(sum(counter.calls.values()), 0)
            self.assertEqual(audit[0]["profile"], profile)

    def test_profile_is_fixed_for_the_process(self):
        server = Server("restricted", lambda _line: None)
        self.assertEqual(server.profile, "restricted")
        with self.assertRaises(ValueError):
            Server("admin", lambda _line: None)

    def test_parallel_children_do_not_share_profile_or_audit(self):
        data = frame(call(1, "lookup_record", {"record": "sample-002"})) + frame(call(2, "review_record", {"record": "sample-002"}))
        children = {profile: subprocess.Popen(server_command(profile), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                              stderr=subprocess.PIPE, env={}, cwd="/")
                    for profile in ("normal", "review", "restricted")}
        results = {profile: child.communicate(data, timeout=20) for profile, child in children.items()}
        expected = {"normal": ["EXECUTED", "APPROVAL_REQUIRED"], "review": ["EXECUTED", "EXECUTED"],
                    "restricted": ["POLICY_DENIED", "APPROVAL_REQUIRED"]}
        for profile, (_out, err) in results.items():
            audit = [json.loads(line) for line in err.decode().splitlines()]
            self.assertEqual([record["decision"] for record in audit], expected[profile])
            self.assertEqual([record["seq"] for record in audit], [1, 2])
            self.assertEqual({record["profile"] for record in audit}, {profile})
            self.assertEqual(children[profile].returncode, 0)
        self.assertEqual(canonical(json.loads(results["normal"][0].splitlines()[0])["id"]), "1")


if __name__ == "__main__":
    unittest.main()
