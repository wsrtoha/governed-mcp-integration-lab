# Contract

This is the whole wire contract of the lab. It is a deliberately small subset of MCP revision 2026-07-28, as published in that revision's basic protocol, versioning, stdio transport, server discovery and tools sections. Nothing here claims conformance with the full revision.

## Commands

```
python3 -B -m mcp_lab server [--profile normal|restricted|review]
python3 -B -m mcp_lab demo [--output NEW_DIRECTORY]
```

`--profile` defaults to `normal`. Any other argument list prints a fixed usage text on stderr, writes nothing on stdout and exits 2 before reading any request. The server exits 1 without further output if its stdout or stderr pipe closes, and 130 without output on an interrupt. `demo --output` creates the named directory and refuses with exit 2 if it already exists or cannot be created. No existing file is ever replaced.

## Frames

| Rule | Bound or behavior |
| --- | --- |
| Framing | One JSON value per line, ended by a line feed. A carriage return before the line feed counts as JSON whitespace. |
| Frame size | At most 8192 bytes, not counting the line feed. |
| Oversized frame | One parse error reply without an ID, then exit 2. Nothing after it is read. |
| Final frame without a line feed | One parse error reply without an ID, then exit 2. |
| Frames per process | 64 complete frames, valid or not, notifications included. Then exit 0 without reading more. |
| End of input | Exit 0. |
| Encoding | Strict UTF-8. Invalid bytes are a parse error. |
| JSON | No duplicate key at any depth, no NaN or Infinity, no number that overflows to infinity, no unpaired surrogate, no raw control character in a string, no second value on the line. |
| Nesting | At most 16 levels of arrays and objects, checked before parsing. |
| Integers | At most 12 digits, not counting a minus sign, checked before conversion. Numbers with a fraction or exponent parse but are never integers. |
| Any other malformed frame | One parse error reply without an ID. Processing continues. |

Error replies use six fixed codes: `-32700 Parse error`, `-32600 Invalid Request`, `-32601 Method not found`, `-32602 Invalid params`, `-32603 Internal error` and `-32022 Unsupported protocol version`. Only `-32022` carries `data`.

Replies are compact JSON with sorted keys, one per line on stdout. Audit lines go to stderr. Neither stream ever repeats malformed input or an exception message.

## Envelope

- Allowed keys: `jsonrpc`, `id`, `method`, `params`. `jsonrpc` must be the string `"2.0"`, `method` a non-empty string and `params`, if present, an object. A batch array is not accepted.
- An ID is an integer from 0 to 1000000, a boolean excluded, or `r` followed by one to six ASCII digits. Null, fractions and other strings are refused, so the server never reflects arbitrary text.
- A message without an ID that passes these checks is a notification. It gets no reply, runs no tool and writes no audit line.
- A failed envelope check gets `-32600 Invalid Request` without an ID. Every later error keeps the exact ID, with its type.

## Metadata

Every request needs `params._meta` with `io.modelcontextprotocol/protocolVersion`, a string, and `io.modelcontextprotocol/clientCapabilities`, an object. `io.modelcontextprotocol/clientInfo` is optional and must be an object if present. It is display information only. Other metadata keys are ignored and never echoed or logged.

| Case | Reply |
| --- | --- |
| Missing or wrongly typed metadata | `-32602 Invalid params` |
| Version `2026-07-28` | accepted |
| Any other version shaped `YYYY-MM-DD` in ASCII digits | `-32022 Unsupported protocol version` with `data` `{"requested": <version>, "supported": ["2026-07-28"]}` |
| Any other version string | `-32602 Invalid params`, without reflecting it |

Metadata is checked before the method name, so an unknown method with valid metadata gets `-32601 Method not found`. There is no handshake and no state between requests. Nothing in metadata, client details or earlier requests changes what a call may do.

## Methods

| Method | Parameters | Result |
| --- | --- | --- |
| `server/discover` | `_meta` only | `{"resultType": "complete", "supportedVersions": ["2026-07-28"], "capabilities": {"tools": {}}, "_meta": {"io.modelcontextprotocol/serverInfo": {"name": "governed-mcp-lab", "version": "0.1.0"}}}` |
| `tools/list` | `_meta` only; `cursor` and any other key are `-32602` | `{"resultType": "complete", "tools": [...]}`, sorted by name, no pagination |
| `tools/call` | exactly `_meta`, `name` (string) and `arguments` (object) | `{"resultType": "complete", "content": [{"type": "text", "text": ...}], "isError": ...}` |

Each catalog entry has exactly `name`, `description` and `inputSchema`. The schemas are closed objects with every property required and `additionalProperties` false:

| Tool | Description | Schema |
| --- | --- | --- |
| `lookup_record` | Read a synthetic record. | `record`: string, one of `sample-001`, `sample-002`, `sample-003` |
| `review_record` | Review an approved synthetic record. | same as `lookup_record` |
| `sum_values` | Sum bounded integers. | `values`: array of 1 to 8 integers, each from -1000 to 1000, booleans excluded |

The `restricted` profile leaves `lookup_record` out of its catalog. Listing is not a grant either way.

## Tool calls

Checks run in this order. The first one that fails decides, and no handler is entered before all have passed.

| Order | Check | Decision | Reply |
| --- | --- | --- | --- |
| 1 | Parameters are exactly `_meta`, a string `name` and an object `arguments` | `INVALID_CALL` | `-32602 Invalid params` |
| 2 | The name is one of the three tools | `UNKNOWN_TOOL` | `-32602 Invalid params` |
| 3 | The arguments match the closed schema | `INVALID_ARGUMENTS` | tool error |
| 4 | Profile `restricted` refuses `lookup_record` | `POLICY_DENIED` | tool error |
| 5 | `review_record` needs profile `review` | `APPROVAL_REQUIRED` | tool error |
| 6 | Profile `review` covers `sample-002` only | `APPROVAL_SCOPE_MISMATCH` | tool error |
| 7 | All passed: the handler runs | `EXECUTED` | tool result |

A tool error is a normal result with `isError` true and the decision code as its text. Successful texts are fixed: `RECORD=sample-001;STATE=READY;UNITS=7`, `RECORD=sample-002;STATE=CHECK;UNITS=4`, `RECORD=sample-003;STATE=READY;UNITS=0`, `REVIEW=sample-002;CLASS=CHECK` and `SUM=<sum>`. If a handler raises, the reply is `-32603 Internal error` and the decision is `INTERNAL_ERROR`. Each call stands alone. Nothing is cached, nothing changes state, and the same ID may be reused after its reply.

## Audit

Every `tools/call` that passes the envelope and metadata checks writes exactly one line to stderr before its reply, even when the call itself is malformed:

```
{"decision":"EXECUTED","executed":true,"profile":"normal","seq":1,"tool":"sum_values"}
```

`seq` counts calls in this process from 1. `tool` is the tool name when it is one of the three, otherwise `unknown`. `executed` is true only when a handler was entered. The line holds no request ID, argument, result, metadata, time, path or exception text. If the line cannot be written, the call gets no reply and the server exits 1. The audit stream is a diagnostic record, not a durable or tamper-evident log.

## Client

The bundled client starts `sys.executable -B -I -c <fixed bootstrap> <package location> --profile <profile>` with no shell, an empty environment and `/` as working directory. The command cannot be chosen from the command line. It sends one request at a time, at most 32 per session, and reads each reply within 3 seconds. Each reply line is capped at 8192 bytes, and each stream at 256 KiB per session. It checks the reply ID and its type and the reply shape, including error codes and the `data` of `-32022`. For discovery and the catalog it requires the exact contract above, compared as encoded JSON so that `true` never stands in for `1`. A successful tool result must have exactly `resultType`, `content` and `isError` and one of the fixed texts of the tool it called. Any mismatch, timeout, early exit, extra output or overflow ends the session with one fixed code and no retry: `CLIENT_TIMEOUT`, `CLIENT_BAD_REPLY`, `CLIENT_UNEXPECTED_OUTPUT`, `CLIENT_CHILD_EXITED`, `CLIENT_OUTPUT_LIMIT`, `CLIENT_REQUEST_LIMIT` or `CLIENT_CONTRACT_MISMATCH`. After that, every further request on the session fails with `CLIENT_SESSION_FAILED`, so a late reply can never answer a new request. Closing a session closes stdin, waits up to 3 seconds, then terminates, kills and reaps the child, and joins both reader threads.
