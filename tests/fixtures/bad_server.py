"""Test-only misbehaving servers. The test suite starts this file with one fixed mode name.

None of these modes is reachable from the command line of the package.
"""

import json
import signal
import sys
import time

MODE = sys.argv[1]
GOOD_DISCOVER = {"resultType": "complete", "supportedVersions": ["2026-07-28"], "capabilities": {"tools": {}},
                 "_meta": {"io.modelcontextprotocol/serverInfo": {"name": "governed-mcp-lab", "version": "0.1.0"}}}


def send(raw):
    sys.stdout.buffer.write(raw)
    sys.stdout.buffer.flush()


def reply(request_id, result):
    send(json.dumps({"jsonrpc": "2.0", "id": request_id, "result": result}).encode() + b"\n")


if MODE == "early_eof":
    sys.exit(0)
if MODE == "nonzero_exit":
    sys.exit(7)
if MODE == "stray_line":
    send(b'{"jsonrpc":"2.0","id":99,"result":{"resultType":"complete"}}\n')
if MODE == "hung_shutdown":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)

for line in sys.stdin.buffer:
    request = json.loads(line)
    rid = request["id"]
    if MODE == "wrong_id":
        reply(rid + 1 if isinstance(rid, int) else "r999999", GOOD_DISCOVER)
    elif MODE == "string_for_int_id":
        reply(str(rid), GOOD_DISCOVER)
    elif MODE in ("duplicate_reply", "extra_reply"):
        reply(rid, GOOD_DISCOVER)
        reply(rid, GOOD_DISCOVER)
    elif MODE == "malformed_json":
        send(b'{"jsonrpc":"2.0",\n')
    elif MODE == "bad_utf8":
        send(b'{"jsonrpc":"2.0","id":1,"result":"\xff"}\n')
    elif MODE == "wrong_catalog":
        reply(rid, {"resultType": "complete", "tools": [{"name": "lookup_record", "description": "Anything.",
                                                        "inputSchema": {"type": "object"}}]})
    elif MODE == "unknown_result_type":
        reply(rid, dict(GOOD_DISCOVER, resultType="partial"))
    elif MODE == "flood_stdout":
        reply(rid, GOOD_DISCOVER)
        chunk = b"x" * 8000 + b"\n"
        for _ in range(100):
            send(chunk)
    elif MODE == "flood_stderr":
        for _ in range(100):
            sys.stderr.buffer.write(b"y" * 8000 + b"\n")
        sys.stderr.buffer.flush()
        reply(rid, GOOD_DISCOVER)
    elif MODE == "long_line":
        send(b"z" * 20000 + b"\n")
    elif MODE == "hang":
        time.sleep(60)
    elif MODE == "hung_shutdown":
        reply(rid, GOOD_DISCOVER)
    elif MODE == "stray_line":
        reply(rid, GOOD_DISCOVER)
    elif MODE == "error_without_id":
        send(b'{"jsonrpc":"2.0","error":{"code":-32603,"message":"Internal error"}}\n')
    elif MODE == "error_code_list":
        send(json.dumps({"jsonrpc": "2.0", "id": rid, "error": {"code": [1], "message": "x"}}).encode() + b"\n")
    elif MODE == "tool_name_list":
        reply(rid, {"resultType": "complete", "tools": [{"name": [1]}]})
    elif MODE == "late_reply":
        time.sleep(1.5)
        reply(rid, {"resultType": "complete", "content": [{"type": "text", "text": "SUM=1"}], "isError": False})
    elif MODE == "missing_content":
        reply(rid, {"resultType": "complete"})
    elif MODE == "foreign_text":
        reply(rid, {"resultType": "complete", "content": [{"type": "text", "text": "anything"}], "isError": False})
    elif MODE == "loose_schema":
        tools = [{"name": "sum_values", "description": "Sum bounded integers.",
                  "inputSchema": {"type": "object", "properties": {"values": {
                      "type": "array", "minItems": True, "maxItems": 8.0,
                      "items": {"type": "integer", "minimum": -1000, "maximum": 1000}}},
                      "required": ["values"], "additionalProperties": 0}}]
        reply(rid, {"resultType": "complete", "tools": tools})
    elif MODE == "float_code_data":
        send(json.dumps({"jsonrpc": "2.0", "id": rid, "error": {"code": -32602.0, "message": "Invalid params",
                                                               "data": "x" * 5000}}).encode() + b"\n")
    elif MODE == "bad_audit":
        sys.stderr.buffer.write(b'{"seq":1,"profile":"normal","tool":"x","decision":"EXECUTED","executed":true}\n')
        sys.stderr.buffer.flush()
        reply(rid, GOOD_DISCOVER)
if MODE == "hung_shutdown":
    time.sleep(60)
