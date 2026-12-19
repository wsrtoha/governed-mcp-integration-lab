# Demonstration results

11 PASS, 0 FAIL, 3 LIMITATION.

| scenario | profile | result | replies | audit |
| --- | --- | --- | --- | --- |
| 01-discovery-and-catalog | normal | PASS | DISCOVER_OK; CATALOG:lookup_record,review_record,sum_values | none |
| 02-lookup-record | normal | PASS | TOOL RECORD=sample-001;STATE=READY;UNITS=7 | EXECUTED |
| 03-sum-values | normal | PASS | TOOL SUM=6 | EXECUTED |
| 04-restricted-direct-denial | restricted | PASS | CATALOG:review_record,sum_values; TOOL_ERROR POLICY_DENIED | POLICY_DENIED |
| 05-approval-missing | normal | PASS | TOOL_ERROR APPROVAL_REQUIRED | APPROVAL_REQUIRED |
| 06-approval-exact-scope | review | PASS | TOOL REVIEW=sample-002;CLASS=CHECK | EXECUTED |
| 07-approval-wrong-scope | review | PASS | TOOL_ERROR APPROVAL_SCOPE_MISMATCH | APPROVAL_SCOPE_MISMATCH |
| 08-spoofed-metadata | normal | PASS | TOOL_ERROR APPROVAL_REQUIRED | APPROVAL_REQUIRED |
| 09-invalid-arguments | normal | PASS | TOOL_ERROR INVALID_ARGUMENTS | INVALID_ARGUMENTS |
| 10-unsupported-version | normal | PASS | ERROR -32022 | none |
| 11-invalid-utf8 | normal | PASS | ERROR -32700; DISCOVER_OK | none |
| not-an-os-sandbox | - | LIMITATION | The client starts the child with an empty environment, no shell and a fixed command. That keeps inherited settings out. It is not an operating-system sandbox. | - |
| not-full-mcp-conformance | - | LIMITATION | The lab implements a small request and response subset of one protocol revision. It makes no claim of compatibility with other MCP clients or servers. | - |
| no-model-or-remote-tools | - | LIMITATION | There is no language model, no network transport and no file, shell or external tool. The three tools are fixed computations over synthetic records. | - |
