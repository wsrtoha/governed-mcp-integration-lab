"""The bundled client against the real server and against fixed misbehaving children.

T01 and T10: the client discovers, lists and calls over real pipes and checks
every reply against its own copy of the contract. T02 and T11: a fixed test-only
child breaks the contract in one way each, and the client must stop with one
fixed error code, retry nothing and leave no process, thread or pipe behind.
"""

import os
import sys
import threading
import time
import unittest

from support import REPO_ROOT

from mcp_lab import client as client_module
from mcp_lab.client import ClientError, Session

FIXTURE = os.path.join(REPO_ROOT, "tests", "fixtures", "bad_server.py")


def bad_session(mode, deadline=1.0):
    return Session("normal", _command=[sys.executable, "-B", "-I", FIXTURE, mode], reply_deadline=deadline)


def reaped(session):
    return session.process.returncode is not None and session.process.stdout.closed \
        and session.process.stderr.closed and session.process.stdin.closed


class RealServer(unittest.TestCase):
    """T01, T10."""

    def test_discover_list_and_call_over_real_pipes(self):
        threads_before = threading.active_count()
        with Session("normal") as session:
            self.assertEqual(session.discover(1)["supportedVersions"], ["2026-07-28"])
            names = [tool["name"] for tool in session.list_tools("r2")]
            self.assertEqual(names, ["lookup_record", "review_record", "sum_values"])
            reply = session.call(3, "sum_values", {"values": [1, 2]})
            self.assertEqual(reply["result"]["content"][0]["text"], "SUM=3")
            self.assertNotEqual(session.process.pid, os.getpid())
        self.assertEqual(session.exit_code, 0)
        self.assertTrue(reaped(session))
        self.assertEqual([record["decision"] for record in session.audit], ["EXECUTED"])
        time.sleep(0.1)
        self.assertEqual(threading.active_count(), threads_before)

    def test_restricted_catalog_and_request_limit(self):
        with Session("restricted") as session:
            self.assertEqual([tool["name"] for tool in session.list_tools(1)], ["review_record", "sum_values"])
            for number in range(2, 33):
                session.discover(number)
            with self.assertRaises(ClientError) as raised:
                session.discover(33)
            self.assertEqual(raised.exception.code, client_module.REQUEST_LIMIT)

    def test_child_command_is_fixed(self):
        command = client_module.server_command("review")
        self.assertEqual(command[0], sys.executable)
        self.assertEqual(command[1:4], ["-B", "-I", "-c"])
        self.assertEqual(command[-2:], ["--profile", "review"])
        self.assertTrue(os.path.isabs(command[5]))
        with self.assertRaises(ValueError):
            client_module.server_command("admin")


class MisbehavingChildren(unittest.TestCase):
    """T02, T11: one fixed error code per fault, no retry, full cleanup."""

    CASES = {
        "wrong_id": client_module.BAD_REPLY,
        "string_for_int_id": client_module.BAD_REPLY,
        "malformed_json": client_module.BAD_REPLY,
        "bad_utf8": client_module.BAD_REPLY,
        "unknown_result_type": client_module.BAD_REPLY,
        "error_without_id": client_module.BAD_REPLY,
        "long_line": client_module.OUTPUT_LIMIT,
        "hang": client_module.TIMEOUT,
        "early_eof": client_module.CHILD_EXITED,
        "nonzero_exit": client_module.CHILD_EXITED,
    }

    def test_each_fault_stops_the_session(self):
        for mode, expected in self.CASES.items():
            with self.subTest(mode=mode):
                session = bad_session(mode)
                with self.assertRaises(ClientError) as raised:
                    session.discover(1)
                self.assertEqual(raised.exception.code, expected)
                try:
                    session.close()
                except ClientError:
                    pass
                self.assertTrue(reaped(session))

    def test_catalog_mismatch(self):
        session = bad_session("wrong_catalog")
        with self.assertRaises(ClientError) as raised:
            session.list_tools(1)
        self.assertEqual(raised.exception.code, client_module.CONTRACT_MISMATCH)
        session.close()
        self.assertTrue(reaped(session))

    def test_faults_found_at_close(self):
        for mode, expected in (("duplicate_reply", client_module.UNEXPECTED_OUTPUT),
                               ("stray_line", client_module.BAD_REPLY),
                               ("flood_stderr", client_module.OUTPUT_LIMIT),
                               ("flood_stdout", client_module.OUTPUT_LIMIT),
                               ("bad_audit", client_module.BAD_REPLY)):
            with self.subTest(mode=mode):
                session = bad_session(mode)
                try:
                    session.discover(1)
                    session.close()
                    raised = None
                except ClientError as error:
                    raised = error.code
                    try:
                        session.close()
                    except ClientError:
                        pass
                self.assertEqual(raised, expected)
                self.assertTrue(reaped(session))

    def test_hung_shutdown_is_killed_and_reaped(self):
        session = bad_session("hung_shutdown")
        session.discover(1)
        original = client_module.CLOSE_DEADLINE
        client_module.CLOSE_DEADLINE = 0.5
        try:
            started = time.monotonic()
            session.close()
        finally:
            client_module.CLOSE_DEADLINE = original
        self.assertLess(time.monotonic() - started, 10)
        self.assertTrue(reaped(session))
        self.assertLess(session.exit_code, 0)


if __name__ == "__main__":
    unittest.main()
