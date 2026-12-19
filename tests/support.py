"""Shared helpers. Every server in these tests is a real child process on real pipes."""

import json
import os
import subprocess
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from mcp_lab.client import server_command  # noqa: E402

META = {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}


def frame(message):
    return json.dumps(message, separators=(",", ":")).encode("utf-8") + b"\n"


def request(request_id, method, **params):
    body = {"_meta": dict(META)}
    body.update(params)
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": body}


def call(request_id, name, arguments):
    return request(request_id, "tools/call", name=name, arguments=arguments)


def run_server(data, profile="normal", timeout=20, command=None):
    """Feed raw bytes to one server child; return (exit, replies, audit, raw stdout, raw stderr)."""
    finished = subprocess.run(command or server_command(profile), input=data, capture_output=True,
                              env={}, cwd="/", timeout=timeout)
    replies = [json.loads(line) for line in finished.stdout.decode("utf-8").splitlines()]
    audit = [json.loads(line) for line in finished.stderr.decode("utf-8").splitlines()]
    return finished.returncode, replies, audit, finished.stdout, finished.stderr


def canonical(value):
    """Typed comparison: true and 1 stay different."""
    return json.dumps(value, sort_keys=True)
