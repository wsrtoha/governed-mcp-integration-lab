# Governed MCP Integration Lab

A local reference lab for one question. What does it take for an MCP client and server, talking over real pipes, to refuse everything outside a small contract and show what they refused? The client starts the server as a separate Python process and exchanges JSON-RPC messages with it over stdin and stdout. The server offers three fixed tools over synthetic data, checks every call against a fixed profile before any tool runs, and writes one audit line per call.

It runs on the Python 3.11+ standard library on Linux. There is no language model, no network transport, no SDK and no dependency at run time.

> **Scope and maturity.** The lab implements a small request and response subset of MCP revision 2026-07-28: `server/discover`, `tools/list` and `tools/call` over stdio. It does not claim conformance with that revision or compatibility with other MCP clients and servers. The three tools are pure computations over synthetic records. The profiles `normal`, `restricted` and `review` are fixed examples picked by the launcher before the process starts. They are not authentication, not a real approval service and not a security perimeter, and the child process is not an operating-system sandbox.

## Example in action

The demonstrations run the bundled client against the bundled server in eleven scenarios, one child process each:

```
python3 -B -m mcp_lab demo --output /tmp/mcp-demo
```

Excerpt from the committed [`demo/results/summary.md`](demo/results/summary.md):

| scenario | profile | result | replies | audit |
| --- | --- | --- | --- | --- |
| 04-restricted-direct-denial | restricted | PASS | CATALOG:review_record,sum_values; TOOL_ERROR POLICY_DENIED | POLICY_DENIED |
| 06-approval-exact-scope | review | PASS | TOOL REVIEW=sample-002;CLASS=CHECK | EXECUTED |
| 08-spoofed-metadata | normal | PASS | TOOL_ERROR APPROVAL_REQUIRED | APPROVAL_REQUIRED |
| 11-invalid-utf8 | normal | PASS | ERROR -32700; DISCOVER_OK | none |

In the spoofed-metadata scenario the request claims an approval in its metadata and names itself `review`. The server ignores both, because only the profile fixed at launch decides. Full run: 11 PASS, 0 FAIL, 3 LIMITATION.

A walkthrough for a first look is in [`docs/demo-guide.md`](docs/demo-guide.md).

## Architecture

```mermaid
flowchart LR
  RUN[/"trusted runner<br/>picks one fixed profile"/] --> CLIENT[bundled client<br/>fixed child command, empty environment]
  CLIENT -- "one JSON-RPC request per line<br/>stdin pipe" --> FRAME[frame reader<br/>8192-byte frames, 64 per process]
  FRAME --> PARSE[strict decoder<br/>UTF-8, depth 16, 12-digit integers]
  PARSE --> ENV[envelope and metadata<br/>typed IDs, protocol 2026-07-28]
  ENV --> CALLS[tools/call checks<br/>call shape, tool, schema, profile, approval]
  CALLS --> TOOLS[three fixed tools<br/>synthetic records and integer sum]
  CALLS --> AUDIT[audit line on stderr<br/>written before the reply]
  TOOLS --> AUDIT
  AUDIT --> REPLY[reply on stdout]
  ENV --> REPLY
  REPLY -- "stdout pipe" --> CLIENT
  CLIENT --> CHECK[client checks<br/>ID, shape, contract, size, deadline]
```

Source: [`architecture/components.mmd`](architecture/components.mmd).

## Tools and decisions

| Tool | Arguments | Normal | Restricted | Review |
| --- | --- | --- | --- | --- |
| `lookup_record` | `record`: one of `sample-001`, `sample-002`, `sample-003` | runs | not listed, refused `POLICY_DENIED` | runs |
| `review_record` | `record`: same three values | refused `APPROVAL_REQUIRED` | refused `APPROVAL_REQUIRED` | runs for `sample-002` only, else `APPROVAL_SCOPE_MISMATCH` |
| `sum_values` | `values`: 1 to 8 integers from -1000 to 1000 | runs | runs | runs |

Checks run in a fixed order, and no tool handler is entered until every one has passed: call shape (`INVALID_CALL`), tool name (`UNKNOWN_TOOL`), argument schema (`INVALID_ARGUMENTS`), then profile and approval. A listed tool is not a grant, and a call never needs discovery first. The full contract, with every bound and error code, is in [`docs/contract.md`](docs/contract.md).

## Usage

```
python3 -B -m mcp_lab server --profile normal
python3 -B -m mcp_lab demo --output NEW_DIRECTORY
```

The `-B` flag is part of the supported command. Without it, Python itself writes bytecode cache files next to the package. The server reads requests on stdin and writes replies on stdout and audit lines on stderr. `demo` without `--output` prints the results JSON on stdout. With `--output`, the directory must not exist yet.

## Testing

```
python3 -B -I -m unittest discover -s tests -v
python3 tests/privacy_scan.py
python3 tests/credential_gate.py && python3 tests/credential_gate.py --unfiltered
```

The acceptance oracle of 66 wire cases was prepared before implementation by a second AI provider and is run unchanged against real child processes. How each requirement is tested is in [`docs/requirements-to-tests.md`](docs/requirements-to-tests.md), results and counts are in [`docs/test-coverage.md`](docs/test-coverage.md), and what the lab does not do is in [`docs/known-limitations.md`](docs/known-limitations.md).

## Authorship

The author set the direction and scope and made the review decisions. A second AI provider wrote the engineering specification and the acceptance oracle before implementation. The implementation and the additional tests were produced with AI assistance.

## License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE).
