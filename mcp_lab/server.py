"""The bundled MCP server: one JSON-RPC request per line on stdin, replies on stdout.

The profile is fixed by the trusted launcher before the process starts and
never changes. Every tools/call that passes envelope and metadata checks gets
exactly one audit line on stderr, written before its reply. A tool handler runs
only after every applicable check has passed.

Framing: each frame is at most MAX_FRAME_BYTES before its line feed. An
oversized frame, or a final frame without a line feed, gets one parse error and
ends the process with exit 2 before anything after it is read. Any other
malformed frame gets a parse error and processing continues. After MAX_FRAMES
complete frames the process exits 0 without reading further.
"""

import os
import sys

from . import contract as c
from .strictjson import DecodeError, decode, encode

ENVELOPE_KEYS = {"jsonrpc", "id", "method", "params"}
METHODS = ("server/discover", "tools/list", "tools/call")


class AuditFailure(Exception):
    """The audit line could not be written; the request gets no reply."""


def _lookup(arguments):
    record = arguments["record"]
    return {"sample-001": "RECORD=sample-001;STATE=READY;UNITS=7",
            "sample-002": "RECORD=sample-002;STATE=CHECK;UNITS=4",
            "sample-003": "RECORD=sample-003;STATE=READY;UNITS=0"}[record]


def _review(arguments):
    return "REVIEW=%s;CLASS=CHECK" % arguments["record"]


def _sum(arguments):
    return "SUM=%d" % sum(arguments["values"])


HANDLERS = {"lookup_record": _lookup, "review_record": _review, "sum_values": _sum}


def valid_arguments(name, arguments):
    """Enforce the fixed closed schema of one tool; no general schema engine."""
    if name == "sum_values":
        if set(arguments) != {"values"}:
            return False
        values = arguments["values"]
        return (type(values) is list and 1 <= len(values) <= 8
                and all(type(item) is int and -1000 <= item <= 1000 for item in values))
    if set(arguments) != {"record"}:
        return False
    return type(arguments["record"]) is str and arguments["record"] in c.RECORDS


class Server:
    """Request handling for one process. Tests may pass their own handlers or audit writer."""

    def __init__(self, profile, audit_write, handlers=None):
        if profile not in c.PROFILES:
            raise ValueError("profile")
        self.profile = profile
        self._audit_write = audit_write
        self._handlers = dict(HANDLERS if handlers is None else handlers)
        self._seq = 0

    # Envelope and metadata ------------------------------------------------

    def handle(self, message):
        """Return the reply object for one decoded frame, or None for a notification."""
        if type(message) is not dict or not set(message) <= ENVELOPE_KEYS:
            return _error(c.INVALID_REQUEST)
        if message.get("jsonrpc") != "2.0" or type(message.get("jsonrpc")) is not str:
            return _error(c.INVALID_REQUEST)
        method = message.get("method")
        if type(method) is not str or not method:
            return _error(c.INVALID_REQUEST)
        if "params" in message and type(message["params"]) is not dict:
            return _error(c.INVALID_REQUEST)
        if "id" not in message:
            return None
        request_id = message["id"]
        if not c.valid_request_id(request_id):
            return _error(c.INVALID_REQUEST)

        params = message.get("params")
        failure = self._check_meta(params)
        if failure is not None:
            return _error(failure[0], request_id, failure[1])
        if method not in METHODS:
            return _error(c.METHOD_NOT_FOUND, request_id)
        if method == "tools/call":
            return self._call(request_id, params)
        if set(params) != {"_meta"}:
            return _error(c.INVALID_PARAMS, request_id)
        if method == "server/discover":
            return _result(request_id, c.DISCOVER_RESULT)
        return _result(request_id, {"resultType": "complete", "tools": c.catalog_for(self.profile)})

    @staticmethod
    def _check_meta(params):
        if type(params) is not dict or type(params.get("_meta")) is not dict:
            return c.INVALID_PARAMS, None
        meta = params["_meta"]
        version = meta.get(c.META_VERSION)
        if type(version) is not str or type(meta.get(c.META_CAPABILITIES)) is not dict:
            return c.INVALID_PARAMS, None
        if c.META_CLIENT_INFO in meta and type(meta[c.META_CLIENT_INFO]) is not dict:
            return c.INVALID_PARAMS, None
        if version == c.PROTOCOL_VERSION:
            return None
        if version.isascii() and c.DATE_SHAPED.fullmatch(version):
            return c.UNSUPPORTED_VERSION, {"supported": [c.PROTOCOL_VERSION], "requested": version}
        return c.INVALID_PARAMS, None

    # Tool calls -----------------------------------------------------------

    def _call(self, request_id, params):
        name = params.get("name")
        tool = name if type(name) is str and name in c.TOOL_NAMES else "unknown"
        if set(params) != {"_meta", "name", "arguments"} or type(name) is not str \
                or type(params["arguments"]) is not dict:
            return self._finish(request_id, tool, c.INVALID_CALL, False, _error(c.INVALID_PARAMS, request_id))
        if tool == "unknown":
            return self._finish(request_id, tool, c.UNKNOWN_TOOL, False, _error(c.INVALID_PARAMS, request_id))
        arguments = params["arguments"]
        decision = self._decide(tool, arguments)
        if decision != c.EXECUTED:
            return self._finish(request_id, tool, decision, False, _result(request_id, c.tool_result(decision, True)))
        try:
            text = self._handlers[tool](arguments)
        except Exception:  # noqa: BLE001 - any handler fault becomes a fixed internal error
            return self._finish(request_id, tool, c.INTERNAL, True, _error(c.INTERNAL_ERROR, request_id))
        return self._finish(request_id, tool, c.EXECUTED, True, _result(request_id, c.tool_result(text, False)))

    def _decide(self, tool, arguments):
        if not valid_arguments(tool, arguments):
            return c.INVALID_ARGUMENTS
        if self.profile == "restricted" and tool == "lookup_record":
            return c.POLICY_DENIED
        if tool == "review_record":
            if self.profile != "review":
                return c.APPROVAL_REQUIRED
            if arguments["record"] != "sample-002":
                return c.APPROVAL_SCOPE_MISMATCH
        return c.EXECUTED

    def _finish(self, _request_id, tool, decision, executed, reply):
        self._seq += 1
        line = {"seq": self._seq, "profile": self.profile, "tool": tool, "decision": decision,
                "executed": executed}
        try:
            self._audit_write(encode(line) + b"\n")
        except Exception:  # noqa: BLE001
            raise AuditFailure() from None
        return reply


def _error(code, request_id=None, data=None):
    error = {"code": code, "message": c.MESSAGES[code]}
    if data is not None:
        error["data"] = data
    reply = {"jsonrpc": "2.0", "error": error}
    if request_id is not None:
        reply["id"] = request_id
    return reply


def _result(request_id, result):
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _writer(stream):
    def write(data):
        stream.write(data)
        stream.flush()
    return write


def serve(profile, stdin, stdout, stderr, handlers=None):
    """Run the frame loop and return the exit code."""
    server = Server(profile, _writer(stderr), handlers)
    send = _writer(stdout)
    frames = 0
    while frames < c.MAX_FRAMES:
        line = stdin.readline(c.MAX_FRAME_BYTES + 2)
        if not line:
            return 0
        if not line.endswith(b"\n") or len(line) - 1 > c.MAX_FRAME_BYTES:
            send(encode(_error(c.PARSE_ERROR)) + b"\n")
            return 2
        frames += 1
        try:
            message = decode(line[:-1])
        except DecodeError:
            send(encode(_error(c.PARSE_ERROR)) + b"\n")
            continue
        try:
            reply = server.handle(message)
        except AuditFailure:
            return 1
        if reply is not None:
            send(encode(reply) + b"\n")
    return 0


def main(argv):
    if len(argv) == 0:
        profile = "normal"
    elif len(argv) == 2 and argv[0] == "--profile" and argv[1] in c.PROFILES:
        profile = argv[1]
    else:
        sys.stderr.write(USAGE)
        return 2
    try:
        return serve(profile, sys.stdin.buffer, sys.stdout.buffer, sys.stderr.buffer)
    except KeyboardInterrupt:
        return 130
    except OSError:
        # The peer closed a pipe. Point both standard streams at the null
        # device so the interpreter's own flush at exit cannot print a
        # warning on stderr, then exit 1.
        null = os.open(os.devnull, os.O_WRONLY)
        os.dup2(null, 1)
        os.dup2(null, 2)
        os.close(null)
        return 1


USAGE = "usage: python3 -B -m mcp_lab server [--profile normal|restricted|review]\n"
