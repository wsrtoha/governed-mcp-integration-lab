"""The audit stream (T08) and its failure paths (T09).

Each audited call writes one line before its reply, holding five fields and
nothing taken from the request. If that line cannot be written, the request
gets no reply and the process stops. A handler fault becomes a fixed internal
error, recorded as executed because the handler was entered.
"""

import io
import json
import unittest

from support import META, call, frame, request

from mcp_lab.server import HANDLERS, AuditFailure, Server, serve

SENTINELS = (b"sentinel", b"r77777", b"777777", b"/tmp", b"clientInfo")


class Records(unittest.TestCase):
    """T08."""

    def test_fields_order_and_no_request_data(self):
        meta = dict(META, **{"io.modelcontextprotocol/clientInfo": {"name": "sentinel"}, "x.sentinel": "/tmp"})
        messages = [
            {"jsonrpc": "2.0", "id": "r77777", "method": "tools/call",
             "params": {"_meta": meta, "name": "sum_values", "arguments": {"values": [777]}}},
            {"jsonrpc": "2.0", "id": 777777, "method": "tools/call",
             "params": {"_meta": meta, "name": "sentinel-tool", "arguments": {"sentinel": 1}}},
            request(3, "tools/list"), request(4, "server/discover"),
            {"jsonrpc": "2.0", "method": "tools/call", "params": {"_meta": META, "name": "sum_values",
                                                                   "arguments": {"values": [1]}}},
            call(5, "lookup_record", {"record": "sample-004"}),
        ]
        out, err = io.BytesIO(), io.BytesIO()
        serve("normal", io.BytesIO(b"".join(frame(m) for m in messages)), out, err)
        lines = err.getvalue().splitlines()
        records = [json.loads(line) for line in lines]
        self.assertEqual(records, [
            {"seq": 1, "profile": "normal", "tool": "sum_values", "decision": "EXECUTED", "executed": True},
            {"seq": 2, "profile": "normal", "tool": "unknown", "decision": "UNKNOWN_TOOL", "executed": False},
            {"seq": 3, "profile": "normal", "tool": "lookup_record", "decision": "INVALID_ARGUMENTS", "executed": False},
        ])
        for line in lines:
            self.assertEqual(line, json.dumps(json.loads(line), sort_keys=True, separators=(",", ":")).encode())
            for sentinel in SENTINELS:
                self.assertNotIn(sentinel, line)
        self.assertIs(type(records[0]["seq"]), int)

    def test_audit_line_comes_before_the_reply(self):
        order = []

        class Stream(io.BytesIO):
            def __init__(self, name):
                super().__init__()
                self.name_ = name

            def write(self, data):
                order.append(self.name_)
                return super().write(data)

        serve("normal", io.BytesIO(frame(call(1, "sum_values", {"values": [1]}))), Stream("out"), Stream("err"))
        self.assertEqual(order, ["err", "out"])


class Failures(unittest.TestCase):
    """T09."""

    def test_audit_failure_gives_no_reply_and_stops(self):
        class Broken(io.BytesIO):
            def write(self, data):
                raise OSError("audit sink unavailable")

        out = io.BytesIO()
        data = frame(call(1, "sum_values", {"values": [1]})) + frame(request(2, "server/discover"))
        code = serve("normal", io.BytesIO(data), out, Broken())
        self.assertEqual((code, out.getvalue()), (1, b""))
        server = Server("normal", lambda _line: (_ for _ in ()).throw(OSError()))
        with self.assertRaises(AuditFailure):
            server.handle(call(1, "sum_values", {"values": [1]}))

    def test_handler_fault_is_a_fixed_internal_error(self):
        def broken(_arguments):
            raise RuntimeError("sentinel traceback text")

        handlers = dict(HANDLERS, sum_values=broken)
        out, err = io.BytesIO(), io.BytesIO()
        code = serve("normal", io.BytesIO(frame(call(1, "sum_values", {"values": [1]}))), out, err, handlers)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue()),
                         {"jsonrpc": "2.0", "id": 1, "error": {"code": -32603, "message": "Internal error"}})
        self.assertEqual(json.loads(err.getvalue()),
                         {"seq": 1, "profile": "normal", "tool": "sum_values", "decision": "INTERNAL_ERROR",
                          "executed": True})
        self.assertNotIn(b"sentinel", out.getvalue() + err.getvalue())


if __name__ == "__main__":
    unittest.main()
