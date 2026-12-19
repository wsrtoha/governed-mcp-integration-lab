# Security

This is a local reference lab on synthetic data. It has no network transport, no accounts, no credentials and no tool that touches files, a shell or an outside service. Every record it serves is a fixed synthetic string.

Please report a problem through a private GitHub security advisory on this repository. Useful reports name the commit, the exact bytes sent to the server and the observed replies, audit lines and exit status.

The server reads frames from stdin within fixed bounds and refuses anything outside its small contract without echoing it. A tool handler runs only after the call shape, the tool name, the closed argument schema and the fixed profile have all been checked. The bundled client starts the server with a fixed command, an empty environment, no shell and the filesystem root as working directory. It reads every reply with a size cap and a deadline, and it always reaps the child. Run as documented, with `python3 -B`, neither side writes a file, except demonstration results in a new directory that the caller names.

None of this is an operating-system sandbox, authentication or a production approval service. The profiles are fixed examples chosen before the process starts. What the lab does not defend against is in [docs/threat-model.md](docs/threat-model.md) and [docs/known-limitations.md](docs/known-limitations.md).

CI runs two checks over the repository's own files. One is a privacy scan, `tests/privacy_scan.py`. The other is a credential-pattern gate, `tests/credential_gate.py`, which runs detect-secrets with its default filters and again with all default filters disabled, each against a reviewed baseline. The privacy scan accepts only the exact reviewed lines in `tests/privacy_reviewed.json`, which here are the two canonical addresses inside the unmodified license text.
