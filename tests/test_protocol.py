"""Envelope, identifiers, metadata (T06) and bounded parsing and framing (T07).

The frame loop is driven in process through byte streams here, so each edge
case is cheap. The oracle runs the same loop on real child processes.
"""

import io
import json
import unittest

from support import META, call, canonical, frame, request

from mcp_lab.server import serve
from mcp_lab.strictjson import DecodeError, decode

PARSE = {"jsonrpc": "2.0", "error": {"code": -32700, "message": "Parse error"}}
INVALID = {"jsonrpc": "2.0", "error": {"code": -32600, "message": "Invalid Request"}}


def drive(data, profile="normal"):
    out, err = io.BytesIO(), io.BytesIO()
    code = serve(profile, io.BytesIO(data), out, err)
    replies = [json.loads(line) for line in out.getvalue().splitlines()]
    audit = [json.loads(line) for line in err.getvalue().splitlines()]
    return code, replies, audit


def params_error(request_id):
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32602, "message": "Invalid params"}}


class Envelope(unittest.TestCase):
    """T06."""

    def test_identifier_edges(self):
        for request_id in (0, 1000000, "r1", "r999999"):
            with self.subTest(request_id=request_id):
                _code, replies, _audit = drive(frame(request(request_id, "server/discover")))
                self.assertEqual(canonical(replies[0]["id"]), canonical(request_id))
        for request_id in (-1, 1000001, "r", "r1234567", "R1", "r1 ", "x1", True, False, None, 1.0, [], {}):
            with self.subTest(request_id=request_id):
                self.assertEqual(drive(frame(request(request_id, "server/discover")))[1], [INVALID])

    def test_envelope_faults_never_reflect_input(self):
        faults = [
            {"jsonrpc": "2.1", "id": 1, "method": "server/discover", "params": {"_meta": META}},
            {"jsonrpc": 2.0, "id": 1, "method": "server/discover", "params": {"_meta": META}},
            {"id": 1, "method": "server/discover", "params": {"_meta": META}},
            {"jsonrpc": "2.0", "id": 1, "method": "", "params": {"_meta": META}},
            {"jsonrpc": "2.0", "id": 1, "method": 7, "params": {"_meta": META}},
            {"jsonrpc": "2.0", "id": 1, "params": {"_meta": META}},
            {"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": []},
            {"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": "sentinel-text"},
            {"jsonrpc": "2.0", "method": "server/discover", "params": {"_meta": META}, "sentinel-key": 1},
            "sentinel-string", 5, None, [],
        ]
        for message in faults:
            with self.subTest(message=str(message)[:60]):
                code, replies, audit = drive(frame(message))
                self.assertEqual((code, replies, audit), (0, [INVALID], []))

    def test_metadata_rules(self):
        cases = [
            ({}, params_error(1)),
            ({"_meta": []}, params_error(1)),
            ({"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}}, params_error(1)),
            ({"_meta": dict(META, **{"io.modelcontextprotocol/protocolVersion": 20260728})}, params_error(1)),
            ({"_meta": dict(META, **{"io.modelcontextprotocol/clientInfo": "sentinel"})}, params_error(1)),
            ({"_meta": dict(META, **{"io.modelcontextprotocol/protocolVersion": "2026-7-28"})}, params_error(1)),
            ({"_meta": dict(META, **{"io.modelcontextprotocol/protocolVersion": "\u0662026-07-28"})}, params_error(1)),
            ({"_meta": dict(META, **{"io.modelcontextprotocol/protocolVersion": "2099-01-01"})},
             {"jsonrpc": "2.0", "id": 1, "error": {"code": -32022, "message": "Unsupported protocol version",
                                                    "data": {"supported": ["2026-07-28"], "requested": "2099-01-01"}}}),
            ({"_meta": dict(META, **{"example.test/extra": {"x": "sentinel"}})}, None),
        ]
        for params, expected in cases:
            message = {"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": params}
            with self.subTest(params=str(params)[:80]):
                replies = drive(frame(message))[1]
                if expected is None:
                    self.assertIn("result", replies[0])
                    self.assertNotIn(b"sentinel", json.dumps(replies).encode())
                else:
                    self.assertEqual(canonical(replies), canonical([expected]))
        no_params = {"jsonrpc": "2.0", "id": 1, "method": "server/discover"}
        self.assertEqual(drive(frame(no_params))[1], [params_error(1)])
        unknown_bad_meta = {"jsonrpc": "2.0", "id": 1, "method": "initialize"}
        self.assertEqual(drive(frame(unknown_bad_meta))[1], [params_error(1)])

    def test_notifications_have_no_effect(self):
        notifications = [
            {"jsonrpc": "2.0", "method": "tools/call", "params": {"_meta": META, "name": "sum_values",
                                                                   "arguments": {"values": [1]}}},
            {"jsonrpc": "2.0", "method": "unknown/method"},
            {"jsonrpc": "2.0", "method": "tools/list", "params": {"_meta": {}}},
        ]
        code, replies, audit = drive(b"".join(frame(item) for item in notifications))
        self.assertEqual((code, replies, audit), (0, [], []))


class Framing(unittest.TestCase):
    """T07."""

    def test_depth_bound(self):
        self.assertIsInstance(decode(b"[" * 16 + b"0" + b"]" * 16), list)
        with self.assertRaises(DecodeError):
            decode(b"[" * 17 + b"0" + b"]" * 17)
        with self.assertRaises(DecodeError):
            decode(b"[" * 200000)
        self.assertEqual(decode(b'{"x":"[[[[[[[[[[[[[[[[[[[[[["}'), {"x": "[" * 22})

    def test_integer_bound(self):
        self.assertEqual(decode(b"999999999999"), 999999999999)
        self.assertEqual(decode(b"-999999999999"), -999999999999)
        for token in (b"1234567890123", b"-1234567890123", b"9" * 5000):
            with self.assertRaises(DecodeError):
                decode(token)
        self.assertEqual(decode(b"1.5"), 1.5)

    def test_decoder_refusals(self):
        for payload in (b'"\\x"', b'{"a":1,"a":1}', b'[{"a":{"b":1,"b":2}}]', b"NaN", b"-Infinity", b"1e999",
                        b'"\\udc00"', b'"a\x01b"', b"{} {}", b"", b" ", b"\xc3", b"\xef\xbb\xbf{}", b"{'a':1}"):
            with self.subTest(payload=payload[:20]):
                with self.assertRaises(DecodeError):
                    decode(payload)
        self.assertEqual(decode(b'"\\ud83d\\ude00"'), "\U0001F600")

    def test_parse_errors_continue_and_never_echo(self):
        data = b'{"sentinel-key":\n' + b"\xff\xfe\n" + b"\n" + frame(request(4, "server/discover"))
        code, replies, _audit = drive(data)
        self.assertEqual(code, 0)
        self.assertEqual(replies[:3], [PARSE, PARSE, PARSE])
        self.assertEqual(replies[3]["id"], 4)

    def test_frame_size_edges_and_line_endings(self):
        body = frame(request(1, "server/discover"))[:-1]
        exact = body + b" " * (8192 - len(body))
        self.assertEqual(drive(exact + b"\n")[1][0]["id"], 1)
        crlf = body + b" " * (8191 - len(body)) + b"\r"
        self.assertEqual(len(crlf), 8192)
        self.assertEqual(drive(crlf + b"\n")[1][0]["id"], 1)
        over = exact + b" "
        code, replies, _audit = drive(over + b"\n" + frame(call(2, "sum_values", {"values": [1]})))
        self.assertEqual((code, replies), (2, [PARSE]))
        code, replies, _audit = drive(b"x" * 50000 + b"\n" + frame(request(3, "server/discover")))
        self.assertEqual((code, replies), (2, [PARSE]))

    def test_truncated_final_frame_ends_with_exit_2(self):
        code, replies, audit = drive(frame(call(1, "sum_values", {"values": [1]})) + b'{"jsonrpc":"2.0"')
        self.assertEqual(code, 2)
        self.assertEqual(replies[-1], PARSE)
        self.assertEqual(len(audit), 1)

    def test_frame_cap_counts_invalid_frames_and_notifications(self):
        filler = [b"{\n", frame({"jsonrpc": "2.0", "method": "x"})] * 32
        code, replies, audit = drive(b"".join(filler) + frame(call(65, "sum_values", {"values": [1]})))
        self.assertEqual(code, 0)
        self.assertEqual(replies, [PARSE] * 32)
        self.assertEqual(audit, [])


if __name__ == "__main__":
    unittest.main()
