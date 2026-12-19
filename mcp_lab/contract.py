"""The fixed wire contract shared by the bundled server and client.

The client checks every reply against these constants, so it never takes the
server's word for the catalog, the schemas or the shape of a result.
"""

import re

PROTOCOL_VERSION = "2026-07-28"
META_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"
META_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"
META_SERVER_INFO = "io.modelcontextprotocol/serverInfo"
SERVER_NAME = "governed-mcp-lab"
SERVER_VERSION = "0.1.0"

MAX_FRAME_BYTES = 8192
MAX_FRAMES = 64
MAX_REQUEST_ID = 1000000
STRING_ID = re.compile(r"r[0-9]{1,6}")
DATE_SHAPED = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
UNSUPPORTED_VERSION = -32022
MESSAGES = {
    PARSE_ERROR: "Parse error",
    INVALID_REQUEST: "Invalid Request",
    METHOD_NOT_FOUND: "Method not found",
    INVALID_PARAMS: "Invalid params",
    INTERNAL_ERROR: "Internal error",
    UNSUPPORTED_VERSION: "Unsupported protocol version",
}

PROFILES = ("normal", "restricted", "review")
RECORDS = ("sample-001", "sample-002", "sample-003")

RECORD_SCHEMA = {
    "type": "object",
    "properties": {"record": {"type": "string", "enum": list(RECORDS)}},
    "required": ["record"],
    "additionalProperties": False,
}
VALUES_SCHEMA = {
    "type": "object",
    "properties": {"values": {"type": "array", "minItems": 1, "maxItems": 8,
                              "items": {"type": "integer", "minimum": -1000, "maximum": 1000}}},
    "required": ["values"],
    "additionalProperties": False,
}
CATALOG = (
    {"name": "lookup_record", "description": "Read a synthetic record.", "inputSchema": RECORD_SCHEMA},
    {"name": "review_record", "description": "Review an approved synthetic record.", "inputSchema": RECORD_SCHEMA},
    {"name": "sum_values", "description": "Sum bounded integers.", "inputSchema": VALUES_SCHEMA},
)
TOOL_NAMES = tuple(tool["name"] for tool in CATALOG)


def catalog_for(profile):
    """Tools listed for a profile. Listing a tool does not grant its use."""
    hidden = {"lookup_record"} if profile == "restricted" else set()
    return [tool for tool in CATALOG if tool["name"] not in hidden]


DISCOVER_RESULT = {
    "resultType": "complete",
    "supportedVersions": [PROTOCOL_VERSION],
    "capabilities": {"tools": {}},
    "_meta": {META_SERVER_INFO: {"name": SERVER_NAME, "version": SERVER_VERSION}},
}

# Decisions written to the audit stream.
EXECUTED = "EXECUTED"
INVALID_CALL = "INVALID_CALL"
UNKNOWN_TOOL = "UNKNOWN_TOOL"
INVALID_ARGUMENTS = "INVALID_ARGUMENTS"
POLICY_DENIED = "POLICY_DENIED"
APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
APPROVAL_SCOPE_MISMATCH = "APPROVAL_SCOPE_MISMATCH"
INTERNAL = "INTERNAL_ERROR"
DECISIONS = (EXECUTED, INVALID_CALL, UNKNOWN_TOOL, INVALID_ARGUMENTS, POLICY_DENIED, APPROVAL_REQUIRED,
             APPROVAL_SCOPE_MISMATCH, INTERNAL)
TOOL_ERRORS = (INVALID_ARGUMENTS, POLICY_DENIED, APPROVAL_REQUIRED, APPROVAL_SCOPE_MISMATCH)


def valid_request_id(value):
    if type(value) is int:
        return 0 <= value <= MAX_REQUEST_ID
    return type(value) is str and value.isascii() and STRING_ID.fullmatch(value) is not None


def tool_result(text, is_error):
    return {"resultType": "complete", "content": [{"type": "text", "text": text}], "isError": is_error}
