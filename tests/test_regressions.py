"""Regression tests for the seven defects the author's own audit found in the first build.

The audit read only the specification and the code, then tried to break the
contract. Each test below failed on the tree before its fix. These are the
author's checks, not a review by a second AI provider.
"""

import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from support import REPO_ROOT, call, frame

from mcp_lab import client as client_module
from mcp_lab.client import ClientError, Session

FIXTURE = os.path.join(REPO_ROOT, "tests", "fixtures", "bad_server.py")


def bad_session(mode, deadline=1.0):
    return Session("normal", _command=[sys.executable, "-B", "-I", FIXTURE, mode], reply_deadline=deadline)


def fault(session, action):
    try:
        action()
    except ClientError as error:
        return error.code
    finally:
        try:
            session.close()
        except ClientError:
            pass
    return None


class ClientContract(unittest.TestCase):

    def test_odd_types_give_a_fixed_code_not_an_exception(self):
        for mode, action in (("error_code_list", lambda s: s.call(1, "sum_values", {"values": [1]})),
                             ("tool_name_list", lambda s: s.list_tools(1))):
            with self.subTest(mode=mode):
                session = bad_session(mode)
                self.assertIn(fault(session, lambda: action(session)),
                              (client_module.BAD_REPLY, client_module.CONTRACT_MISMATCH))

    def test_a_failed_session_refuses_every_later_request(self):
        session = bad_session("late_reply")
        with self.assertRaises(ClientError) as first:
            session.call(7, "sum_values", {"values": [1]})
        self.assertEqual(first.exception.code, client_module.TIMEOUT)
        time.sleep(0.8)
        self.assertEqual(fault(session, lambda: session.call(7, "sum_values", {"values": [2]})),
                         client_module.SESSION_FAILED)
        self.assertEqual(session.requests, 1)

    def test_call_results_must_match_the_fixed_shape_and_texts(self):
        for mode in ("missing_content", "foreign_text"):
            with self.subTest(mode=mode):
                session = bad_session(mode)
                self.assertEqual(fault(session, lambda: session.call(1, "sum_values", {"values": [1]})),
                                 client_module.CONTRACT_MISMATCH)

    def test_contract_comparison_is_typed(self):
        session = bad_session("loose_schema")
        self.assertEqual(fault(session, lambda: session.list_tools(1)), client_module.CONTRACT_MISMATCH)
        session = bad_session("float_code_data")
        self.assertEqual(fault(session, lambda: session.call(1, "sum_values", {"values": [1]})),
                         client_module.BAD_REPLY)


class ServerExits(unittest.TestCase):

    def test_closed_stdout_gives_exit_1_and_nothing_but_audit_on_stderr(self):
        reader, writer = os.pipe()
        os.close(reader)
        try:
            finished = subprocess.run(client_module.server_command("normal"),
                                      input=frame(call(1, "sum_values", {"values": [1]})) * 3,
                                      stdout=writer, stderr=subprocess.PIPE, env={}, cwd="/", timeout=20)
        finally:
            os.close(writer)
        self.assertEqual(finished.returncode, 1)
        for line in finished.stderr.splitlines():
            self.assertTrue(line.startswith(b'{"decision":'), line)

    def test_interrupt_exits_quietly(self):
        process = subprocess.Popen(client_module.server_command("normal"), stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={}, cwd="/")
        time.sleep(0.5)
        process.send_signal(signal.SIGINT)
        out, err = process.communicate(timeout=10)
        self.assertEqual((process.returncode, out, err), (130, b"", b""))

    def test_demo_reports_a_missing_parent_plainly(self):
        with tempfile.TemporaryDirectory() as directory:
            target = os.path.join(directory, "absent", "out")
            finished = subprocess.run([sys.executable, "-B", "-m", "mcp_lab", "demo", "--output", target],
                                      capture_output=True, cwd=REPO_ROOT, timeout=60)
            self.assertEqual(finished.returncode, 2)
            self.assertEqual(finished.stderr, b"demo: cannot create the output directory\n")


if __name__ == "__main__":
    unittest.main()
