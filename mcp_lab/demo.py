"""Demonstrations: the bundled client against the bundled server, one child process per scenario.

The scenarios and their expected outcomes are in demo/expected.json, written
by hand from the contract. This module only runs the steps and compares. The
results contain no time, path, process ID or version of the machine, so two
runs produce the same bytes.

Without --output the results JSON goes to stdout. With --output the directory
must not exist yet; it is created and receives results.json and summary.md.
Nothing else is written, and an existing file is never replaced.
"""

import json
import os
import sys

from .client import ClientError, Session
from .contract import PROFILES

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPECTED = os.path.join(ROOT, "demo", "expected.json")

LIMITATIONS = [
    ("not-an-os-sandbox",
     "The client starts the child with an empty environment, no shell and a fixed command. "
     "That keeps inherited settings out. It is not an operating-system sandbox."),
    ("not-full-mcp-conformance",
     "The lab implements a small request and response subset of one protocol revision. "
     "It makes no claim of compatibility with other MCP clients or servers."),
    ("no-model-or-remote-tools",
     "There is no language model, no network transport and no file, shell or external tool. "
     "The three tools are fixed computations over synthetic records."),
]


def _run_step(session, step):
    kind = step["kind"]
    if kind == "discover":
        session.discover(step["id"])
        return "DISCOVER_OK"
    if kind == "list":
        tools = session.list_tools(step["id"])
        return "CATALOG:" + ",".join(tool["name"] for tool in tools)
    if kind == "call":
        return session.call(step["id"], step["name"], step["arguments"])
    frame = bytes.fromhex(step["hex"]) if "hex" in step else step["text"].encode("utf-8")
    return session.send_raw(frame + b"\n", step.get("id"))


def run_scenario(scenario):
    if scenario["profile"] not in PROFILES:
        raise ValueError("profile")
    replies, failure = [], None
    session = Session(scenario["profile"])
    try:
        for step in scenario["steps"]:
            replies.append(_run_step(session, step))
    except ClientError as error:
        failure = error.code
    finally:
        try:
            exit_code = session.close()
        except ClientError as error:
            failure = failure or error.code
            exit_code = session.exit_code
    expect = scenario["expect"]
    actual = {"replies": replies, "audit": session.audit, "exit": exit_code}
    passed = failure is None and _same(actual, expect)
    return {
        "scenario": scenario["scenario"],
        "title": scenario["title"],
        "profile": scenario["profile"],
        "result": "PASS" if passed else "FAIL",
        "client_error": failure,
        "exit_code": exit_code,
        "replies": [_summary(reply) for reply in replies],
        "audit_decisions": [record["decision"] for record in session.audit],
    }


def _same(left, right):
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def _summary(reply):
    if isinstance(reply, str):
        return reply
    if "error" in reply:
        return "ERROR %d" % reply["error"]["code"]
    content = reply["result"]["content"][0]["text"]
    return ("TOOL_ERROR " if reply["result"]["isError"] else "TOOL ") + content


def build_results():
    with open(EXPECTED, encoding="utf-8") as handle:
        scenarios = json.load(handle)["scenarios"]
    results = [run_scenario(scenario) for scenario in sorted(scenarios, key=lambda s: s["scenario"])]
    for key, statement in LIMITATIONS:
        results.append({"scenario": key, "title": statement, "result": "LIMITATION"})
    counts = {label: sum(1 for item in results if item["result"] == label) for label in ("PASS", "FAIL", "LIMITATION")}
    return {"counts": counts, "results": results}


def render_summary(document):
    counts = document["counts"]
    lines = ["# Demonstration results", "",
             "%d PASS, %d FAIL, %d LIMITATION." % (counts["PASS"], counts["FAIL"], counts["LIMITATION"]), "",
             "| scenario | profile | result | replies | audit |", "| --- | --- | --- | --- | --- |"]
    for item in document["results"]:
        if item["result"] == "LIMITATION":
            lines.append("| %s | - | LIMITATION | %s | - |" % (item["scenario"], item["title"]))
            continue
        lines.append("| %s | %s | %s | %s | %s |" % (
            item["scenario"], item["profile"], item["result"], "; ".join(item["replies"]),
            ", ".join(item["audit_decisions"]) or "none"))
    return "\n".join(lines) + "\n"


def _write_new(path, text):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def main(argv):
    if argv and not (len(argv) == 2 and argv[0] == "--output" and argv[1]):
        sys.stderr.write("usage: python3 -B -m mcp_lab demo [--output NEW_DIRECTORY]\n")
        return 2
    document = build_results()
    text = json.dumps(document, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    if not argv:
        sys.stdout.write(text)
    else:
        try:
            os.mkdir(argv[1])
        except FileExistsError:
            sys.stderr.write("demo: the output directory must not exist yet\n")
            return 2
        except OSError:
            sys.stderr.write("demo: cannot create the output directory\n")
            return 2
        _write_new(os.path.join(argv[1], "results.json"), text)
        _write_new(os.path.join(argv[1], "summary.md"), render_summary(document))
    return 0 if document["counts"]["FAIL"] == 0 else 1
