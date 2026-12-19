# ADR 001: fixed launch profiles instead of request-borne approvals

Status: accepted for v0.1.0.

## Context

The lab shows a server that refuses calls it should not run. If a request could carry its own approval, in metadata, client details or arguments, the refusal would depend on trusting the peer, which is exactly what the lab must not do. A real approval service would need identity, expiry and storage, which is far outside a small synthetic lab.

## Decision

The trusted runner picks one of three closed profiles before the server process starts. The profile never changes during the process and nothing in a request can change it. `restricted` refuses one tool, `review` grants one tool for one record, and `normal` grants neither. Every call is checked against the profile on every request, whether or not the client ran discovery.

## Consequences

- Spoofed metadata, approval flags in arguments and direct calls without discovery all have no effect, and the tests show it.
- The approval is a fixture. It is not single-use, not time-limited and not tied to any identity, and the documentation says so.
- Testing a different grant means starting another process with another profile.
