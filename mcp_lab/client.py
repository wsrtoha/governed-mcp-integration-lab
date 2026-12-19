"""The bundled client: starts the bundled server as a child process and talks to it over pipes.

The child command is fixed: the running interpreter with -B and -I, a fixed
bootstrap that imports this package from its own absolute location, and a
profile from the closed list. There is no shell, the environment is empty and
the working directory is the filesystem root. That keeps inherited settings
out of the child. It is not an operating-system sandbox.

Every reply is read with a deadline and a size cap, checked against the
request it answers and against the fixed contract. Anything unexpected ends
the session with one fixed error code and no retry. Closing always drains both
streams, closes the pipes, waits, then terminates, kills and reaps the child.
"""

import os
import queue
import re
import subprocess
import sys
import threading

from . import contract as c
from .strictjson import DecodeError, decode, encode

PACKAGE_PARENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOOTSTRAP = ("import sys; sys.path.insert(0, sys.argv[1]); from mcp_lab.server import main; "
             "sys.exit(main(sys.argv[2:]))")
STREAM_CAP = 256 * 1024
REPLY_DEADLINE = 3.0
CLOSE_DEADLINE = 3.0
MAX_REQUESTS = 32
META = {c.META_VERSION: c.PROTOCOL_VERSION, c.META_CAPABILITIES: {}}


class ClientError(Exception):
    """A fixed failure code; never carries peer data."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


TIMEOUT = "CLIENT_TIMEOUT"
BAD_REPLY = "CLIENT_BAD_REPLY"
UNEXPECTED_OUTPUT = "CLIENT_UNEXPECTED_OUTPUT"
CHILD_EXITED = "CLIENT_CHILD_EXITED"
OUTPUT_LIMIT = "CLIENT_OUTPUT_LIMIT"
REQUEST_LIMIT = "CLIENT_REQUEST_LIMIT"
CONTRACT_MISMATCH = "CLIENT_CONTRACT_MISMATCH"
SESSION_FAILED = "CLIENT_SESSION_FAILED"

SUCCESS_TEXTS = {
    "lookup_record": re.compile(r"RECORD=sample-001;STATE=READY;UNITS=7|RECORD=sample-002;STATE=CHECK;UNITS=4"
                                r"|RECORD=sample-003;STATE=READY;UNITS=0"),
    "review_record": re.compile(r"REVIEW=sample-002;CLASS=CHECK"),
    "sum_values": re.compile(r"SUM=-?[0-9]{1,4}"),
}


def server_command(profile):
    if profile not in c.PROFILES:
        raise ValueError("profile")
    return [sys.executable, "-B", "-I", "-c", BOOTSTRAP, PACKAGE_PARENT, "--profile", profile]


class _Reader(threading.Thread):
    """Reads one stream into bounded lines; marks overflow instead of buffering more."""

    def __init__(self, stream, line_limit):
        super().__init__(daemon=True)
        self.stream = stream
        self.line_limit = line_limit
        self.lines = queue.Queue()
        self.total = 0
        self.overflow = False

    def run(self):
        try:
            while True:
                line = self.stream.readline(self.line_limit + 2)
                if not line:
                    break
                self.total += len(line)
                if self.total > STREAM_CAP or len(line) - 1 > self.line_limit or not line.endswith(b"\n"):
                    self.overflow = True
                    self.lines.put(None)
                    while self.stream.read(65536):
                        pass
                    break
                self.lines.put(line[:-1])
        except (OSError, ValueError):
            self.overflow = True
        finally:
            self.lines.put(None)


class Session:
    """One child server process. `_command` exists for test fixtures only and is not exposed by the CLI."""

    def __init__(self, profile, _command=None, reply_deadline=REPLY_DEADLINE):
        self.profile = profile
        self.reply_deadline = reply_deadline
        command = server_command(profile) if _command is None else _command
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, shell=False, env={}, cwd="/",
                                        close_fds=True)
        self._out = _Reader(self.process.stdout, c.MAX_FRAME_BYTES)
        self._err = _Reader(self.process.stderr, c.MAX_FRAME_BYTES)
        self._out.start()
        self._err.start()
        self.requests = 0
        self.exit_code = None
        self.audit = []
        self._closed = False
        self._failed = False

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()

    # Sending --------------------------------------------------------------

    def _write(self, data):
        try:
            self.process.stdin.write(data)
            self.process.stdin.flush()
        except (BrokenPipeError, OSError, ValueError):
            raise ClientError(CHILD_EXITED) from None

    def _next_reply(self):
        try:
            line = self._out.lines.get(timeout=self.reply_deadline)
        except queue.Empty:
            raise ClientError(TIMEOUT) from None
        if line is None:
            raise ClientError(OUTPUT_LIMIT if self._out.overflow else CHILD_EXITED)
        try:
            return decode(line)
        except DecodeError:
            raise ClientError(BAD_REPLY) from None

    def _exchange(self, data, request_id):
        """Send one frame and return its checked reply. Any failure ends the session for good."""
        if self._failed or self._closed:
            raise ClientError(SESSION_FAILED)
        if self.requests >= MAX_REQUESTS:
            raise ClientError(REQUEST_LIMIT)
        self.requests += 1
        try:
            self._write(data)
            reply = self._next_reply()
            _check_reply(reply, request_id)
        except ClientError:
            self._failed = True
            raise
        return reply

    def _fail(self, code):
        self._failed = True
        raise ClientError(code)

    def request(self, request_id, method, params=None):
        """Send one request and return its validated reply object."""
        message = {"jsonrpc": "2.0", "id": request_id, "method": method,
                   "params": {"_meta": dict(META)} if params is None else params}
        return self._exchange(encode(message) + b"\n", request_id)

    def send_raw(self, frame, request_id=None):
        """Send fixed bytes as one frame and return the decoded reply (used to demonstrate refusals)."""
        return self._exchange(frame, request_id)

    # Typed helpers --------------------------------------------------------

    def discover(self, request_id):
        reply = self.request(request_id, "server/discover")
        if "result" not in reply or encode(reply["result"]) != encode(c.DISCOVER_RESULT):
            self._fail(CONTRACT_MISMATCH)
        return reply["result"]

    def list_tools(self, request_id):
        reply = self.request(request_id, "tools/list")
        result = reply.get("result")
        if type(result) is not dict or set(result) != {"resultType", "tools"} \
                or result["resultType"] != "complete" or type(result["tools"]) is not list:
            self._fail(CONTRACT_MISMATCH)
        known = {tool["name"]: encode(tool) for tool in c.CATALOG}
        names = []
        for tool in result["tools"]:
            name = tool.get("name") if type(tool) is dict else None
            if type(name) is not str or known.get(name) != encode(tool):
                self._fail(CONTRACT_MISMATCH)
            names.append(name)
        if names != sorted(set(names)):
            self._fail(CONTRACT_MISMATCH)
        return result["tools"]

    def call(self, request_id, name, arguments):
        """Call a tool. A successful reply must have the exact result shape and a fixed text for that tool."""
        params = {"_meta": dict(META), "name": name, "arguments": arguments}
        reply = self.request(request_id, "tools/call", params)
        if "result" in reply:
            result = reply["result"]
            if set(result) != {"resultType", "content", "isError"}:
                self._fail(CONTRACT_MISMATCH)
            text = result["content"][0]["text"]
            pattern = SUCCESS_TEXTS.get(name)
            if not result["isError"] and (pattern is None or pattern.fullmatch(text) is None):
                self._fail(CONTRACT_MISMATCH)
        return reply

    # Closing --------------------------------------------------------------

    def close(self):
        """End the session and return the exit code. Safe to call more than once."""
        if self._closed:
            return self.exit_code
        self._closed = True
        try:
            self.process.stdin.close()
        except OSError:
            pass
        try:
            self.exit_code = self.process.wait(timeout=CLOSE_DEADLINE)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            try:
                self.exit_code = self.process.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.exit_code = self.process.wait()
        self._out.join(CLOSE_DEADLINE)
        self._err.join(CLOSE_DEADLINE)
        for stream in (self.process.stdout, self.process.stderr):
            try:
                stream.close()
            except OSError:
                pass
        extra = []
        while True:
            try:
                item = self._out.lines.get_nowait()
            except queue.Empty:
                break
            if item is not None:
                extra.append(item)
        if self._out.overflow or self._err.overflow:
            raise ClientError(OUTPUT_LIMIT)
        if extra:
            raise ClientError(UNEXPECTED_OUTPUT)
        self.audit = self._collect_audit()
        return self.exit_code

    def _collect_audit(self):
        records = []
        while True:
            try:
                item = self._err.lines.get_nowait()
            except queue.Empty:
                break
            if item is None:
                continue
            try:
                record = decode(item)
            except DecodeError:
                raise ClientError(BAD_REPLY) from None
            if not _valid_audit(record):
                raise ClientError(BAD_REPLY)
            records.append(record)
        return records


def _valid_audit(record):
    return (type(record) is dict and set(record) == {"seq", "profile", "tool", "decision", "executed"}
            and type(record["seq"]) is int and record["seq"] >= 1 and record["profile"] in c.PROFILES
            and (record["tool"] in c.TOOL_NAMES or record["tool"] == "unknown")
            and record["decision"] in c.DECISIONS and type(record["executed"]) is bool)


def _check_reply(reply, request_id):
    """Shape and identity checks shared by every reply."""
    if type(reply) is not dict or reply.get("jsonrpc") != "2.0":
        raise ClientError(BAD_REPLY)
    if "error" in reply:
        error = reply["error"]
        allowed = {"jsonrpc", "error"} if "id" not in reply else {"jsonrpc", "error", "id"}
        if set(reply) != allowed or type(error) is not dict or type(error.get("code")) is not int \
                or error["code"] not in c.MESSAGES or error.get("message") != c.MESSAGES[error["code"]]:
            raise ClientError(BAD_REPLY)
        if error["code"] == c.UNSUPPORTED_VERSION:
            data = error.get("data")
            if set(error) != {"code", "message", "data"} or type(data) is not dict \
                    or set(data) != {"requested", "supported"} or type(data["requested"]) is not str \
                    or encode(data["supported"]) != encode([c.PROTOCOL_VERSION]):
                raise ClientError(BAD_REPLY)
        elif set(error) != {"code", "message"}:
            raise ClientError(BAD_REPLY)
    elif set(reply) != {"jsonrpc", "id", "result"} or type(reply["result"]) is not dict \
            or reply["result"].get("resultType") != "complete":
        raise ClientError(BAD_REPLY)
    if "id" not in reply and request_id is not None:
        raise ClientError(BAD_REPLY)
    if "id" in reply:
        if request_id is None or reply["id"] != request_id or type(reply["id"]) is not type(request_id):
            raise ClientError(BAD_REPLY)
    elif "result" in reply:
        raise ClientError(BAD_REPLY)
    if "result" in reply and "content" in reply["result"]:
        result = reply["result"]
        content = result.get("content")
        if set(result) != {"resultType", "content", "isError"} or type(result["isError"]) is not bool \
                or type(content) is not list or len(content) != 1 or type(content[0]) is not dict \
                or set(content[0]) != {"type", "text"} or content[0]["type"] != "text" \
                or type(content[0]["text"]) is not str:
            raise ClientError(BAD_REPLY)
        if result["isError"] and content[0]["text"] not in c.TOOL_ERRORS:
            raise ClientError(BAD_REPLY)
