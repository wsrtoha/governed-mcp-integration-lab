# Threat model and trust boundaries

## What is trusted

- The runner that picks the profile and starts the client. The profile is fixed before the server process starts and cannot change afterward.
- The bundled server code and its three handlers. They are pure computations over constants.
- The Python interpreter and the operating system. The lab does not defend against a hostile host.

## What is not trusted

- Every byte that arrives on the server's stdin. A peer may send malformed JSON, oversized frames, deep nesting, huge numbers, invalid UTF-8, spoofed metadata, approval claims inside arguments or parameters, unknown tools and direct calls without discovery.
- Every byte that arrives on the client's stdout and stderr pipes. A misbehaving server may reply with the wrong ID, reply twice, send malformed or oversized output, flood a stream, hang, exit early or ignore shutdown.

## Boundaries enforced

| Boundary | Enforcement |
| --- | --- |
| Input size and shape | Frame and nesting bounds and integer-length limits checked before work grows with the input. Strict decoding refuses everything else with a fixed error. |
| Reflection | No reply or audit line contains request text. IDs are limited to integers and `r` plus digits, so even an echoed ID is not free text. |
| Authorization | One fixed profile per process. Every call is checked on every request. Metadata, client details, discovery history and argument contents have no effect on the decision. |
| Effects | Handlers run only after all checks pass. They read constants, write nothing and keep no state. |
| Streams | Replies only on stdout, audit lines only on stderr. |
| Child process | Fixed command, no shell, empty environment, root working directory, bounded reads, deadlines, terminate, kill and reap. |

## Out of scope

- Authentication, identity, real approvals, expiry, replay prevention and role management.
- Isolation of the child process. An empty environment keeps inherited settings out but is not a sandbox.
- Denial of service beyond the stated per-process bounds.
- Remote transports, other protocol revisions, other MCP clients and servers.
- Durable or tamper-evident logging.
