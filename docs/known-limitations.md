# Known limitations

- The lab implements a small subset of MCP revision 2026-07-28 over stdio. It makes no claim of conformance with that revision or of compatibility with other MCP clients and servers.
- There is no language model, no remote transport and no tool that touches files, a shell, a database or a network. The three tools are fixed computations over synthetic records.
- Profiles are fixed examples, not authentication or a real approval service. The `review` approval is not single-use, does not expire and is not tied to an identity.
- Starting the child with an empty environment and no shell keeps inherited settings out. It is not an operating-system sandbox, and the lab does not defend against a hostile host.
- The bounds on frames, nesting, integers, streams and requests are lab limits, not a production defense against denial of service.
- The audit stream is a diagnostic record on stderr. It is not durable, not transactional and not tamper-evident.
- The client sends one request at a time. There is no concurrency within a session and no cancellation.
- Linux only. Other operating systems are not tested.
- The supported commands use `python3 -B`. Without `-B`, the interpreter writes bytecode cache files next to the package. That is Python's behavior, not the lab's, but it is a write all the same.
