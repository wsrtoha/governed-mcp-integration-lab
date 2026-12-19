# Test coverage

The suite has 54 test methods in nine files.

- `tests/test_oracle.py` runs the acceptance oracle: 66 wire cases with 134 expected replies and 36 expected audit lines, prepared before implementation by a second AI provider. Each case goes to a real server child process as raw bytes. The complete reply list, audit list and exit status are compared with typed identity, so `1` and `true` never match. The harness checks the oracle file against its recorded digest first.
- `tests/test_protocol.py` covers the envelope, identifiers, metadata and notifications. It also covers every parsing and framing edge: depth 16 and 17, integers of 12 and 13 digits, bad escapes, duplicate keys at depth, surrogates, truncated input, trailing data, CRLF, the exact 8192-byte frame and the 64-frame cap.
- `tests/test_tools.py` checks the handlers and schemas. It replaces each handler with a counting wrapper to show that no refusal ever enters one. It also runs the three profiles in parallel child processes, which share neither decisions nor audit counts.
- `tests/test_audit.py` checks the five audit fields, their order on the wire and that no request data reaches them. It also covers the two failure paths, an audit write that fails and a handler that raises.
- `tests/test_client.py` runs the client against the real server. It also runs it against a test-only fixture that misbehaves in one fixed way per run: wrong or retyped ID, duplicate or stray reply, malformed JSON, invalid UTF-8, wrong catalog, unknown result type, error without ID, stdout and stderr floods, an overlong line, a hang, an early exit, a nonzero exit and a server that ignores shutdown. Each run must end with the expected fixed code, no retry and a reaped child.
- `tests/test_boundary.py` checks the child launch arguments. An audit hook shows that the server opens no socket, starts no process and opens no file for writing. The documented commands run from a fresh writable copy with a synthetic sentinel in the environment, and every file is compared before and after. Finally the test kills a client and checks that its server does not keep running.
- `tests/test_regressions.py` holds one test per defect found by the author's own audit of the first build, described in `docs/review-history.md`. Each failed on the tree before its fix.
- `tests/test_demos.py` runs the demonstrations twice in separate directories and compares both runs with the committed results, byte for byte.
- `tests/test_docs.py` checks that the documents agree with the code and the results. It covers the diagram, the demonstration excerpt and totals, the counts in this file and every error code, decision, tool and client code in the contract. It also checks the requirements matrix, the version and that no web address appears outside the license.

## Author results on v0.1.0

These are the author's own runs on the tree extracted from the candidate archive. They are not the second AI provider's review.

| Run | Methods | Passed | Skipped | ResourceWarning |
| --- | --- | --- | --- | --- |
| CPython 3.11, root | 54 | 54 | 0 | 0 |
| CPython 3.12, root | 54 | 54 | 0 | 0 |
| CPython 3.13, root | 54 | 54 | 0 | 0 |
| CPython 3.13, unprivileged, no network | 54 | 54 | 0 | 0 |
