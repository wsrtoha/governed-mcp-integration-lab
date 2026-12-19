"""Execution boundary and lifecycle (T12, T14).

The tests run the documented commands from a fresh writable copy with a
synthetic sentinel in the environment, then compare every file before and
after. They also check the child launch arguments, the command-line refusals,
and that an interrupted client leaves no running server behind.
"""

import hashlib
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from support import REPO_ROOT, call, frame

from mcp_lab import client as client_module

SENTINEL = "SYNTHETIC_SENTINEL_VALUE_4242"
PROBE = r"""
import io, sys
events = []
def hook(name, args):
    if name.startswith(("socket.", "subprocess.", "os.system", "os.exec", "os.posix_spawn", "os.fork",
                        "os.remove", "os.rename", "os.unlink", "os.mkdir", "shutil.")):
        events.append(name)
    if name == "open" and len(args) > 2 and isinstance(args[2], int) and args[2] & 0o3:
        events.append("open-write")
    if name == "open" and len(args) > 1 and isinstance(args[1], str) and any(c in args[1] for c in "wax+"):
        events.append("open-write")
sys.addaudithook(hook)
sys.path.insert(0, sys.argv[1])
from mcp_lab.server import serve
out, err = io.BytesIO(), io.BytesIO()
serve("normal", io.BytesIO(sys.stdin.buffer.read()), out, err)
sys.stdout.write(repr(sorted(set(events))))
"""


def tree(root):
    found = {}
    for folder, dirs, files in os.walk(root):
        dirs.sort()
        for name in files + [d + "/" for d in dirs]:
            path = os.path.join(folder, name)
            if name.endswith("/"):
                found[os.path.relpath(path, root)] = "dir"
                continue
            with open(path, "rb") as handle:
                found[os.path.relpath(path, root)] = hashlib.sha256(handle.read()).hexdigest()
    return found


def fresh_copy(directory):
    copy = os.path.join(directory, "checkout")
    os.mkdir(copy)
    for name in ("mcp_lab", "demo"):
        shutil.copytree(os.path.join(REPO_ROOT, name), os.path.join(copy, name),
                        ignore=shutil.ignore_patterns("__pycache__", "results"))
    return copy


class Boundary(unittest.TestCase):
    """T12."""

    def test_child_launch_arguments(self):
        captured = {}
        real = client_module.subprocess.Popen

        def spy(command, **kwargs):
            captured.update(kwargs, command=command)
            return real(command, **kwargs)

        client_module.subprocess.Popen = spy
        try:
            session = client_module.Session("normal")
            session.close()
        finally:
            client_module.subprocess.Popen = real
        self.assertEqual(captured["env"], {})
        self.assertIs(captured["shell"], False)
        self.assertEqual(captured["cwd"], "/")
        self.assertEqual(captured["command"], client_module.server_command("normal"))

    def test_server_opens_no_socket_process_or_writable_file(self):
        data = frame(call(1, "sum_values", {"values": [1]})) + b"\xff\n" + frame(call(2, "lookup_record", {"record": 1}))
        finished = subprocess.run([sys.executable, "-B", "-I", "-c", PROBE, REPO_ROOT], input=data,
                                  capture_output=True, timeout=30)
        self.assertEqual((finished.stdout, finished.stderr), (b"[]", b""))

    def test_documented_commands_write_nothing_and_leak_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            copy = fresh_copy(directory)
            before = tree(copy)
            env = {"PATH": os.environ.get("PATH", ""), "SYNTHETIC_SENTINEL": SENTINEL}
            runs = [
                (["demo"], 0, None),
                (["server"], 0, frame(call(1, "sum_values", {"values": [1]}))),
                (["server", "--profile", "review"], 2, b"\xff"),
                (["server", "--profile", "admin"], 2, b""),
            ]
            for args, expected, stdin in runs:
                with self.subTest(args=args):
                    finished = subprocess.run([sys.executable, "-B", "-m", "mcp_lab", *args], input=stdin or b"",
                                              capture_output=True, cwd=copy, env=env, timeout=60)
                    self.assertEqual(finished.returncode, expected)
                    for stream in (finished.stdout, finished.stderr):
                        self.assertNotIn(SENTINEL.encode(), stream)
                        self.assertNotIn(directory.encode(), stream)
                    self.assertEqual(tree(copy), before)


class Lifecycle(unittest.TestCase):
    """T14."""

    def test_command_line_refusals_do_no_work(self):
        for args in (["server", "--profile"], ["server", "--profile", "admin"], ["server", "--unknown"],
                     ["server", "--profile", "normal", "extra"], ["server", "--profile=normal"], [], ["shell"],
                     ["demo", "--output"], ["demo", "--format", "x"]):
            with self.subTest(args=args):
                finished = subprocess.run([sys.executable, "-B", "-m", "mcp_lab", *args],
                                          input=frame(call(1, "sum_values", {"values": [1]})),
                                          capture_output=True, cwd=REPO_ROOT, timeout=30)
                self.assertEqual(finished.returncode, 2)
                self.assertEqual(finished.stdout, b"")
                self.assertTrue(finished.stderr.startswith(b"usage: python3 -B -m mcp_lab "))

    def test_demo_never_replaces_existing_output(self):
        with tempfile.TemporaryDirectory() as directory:
            target = os.path.join(directory, "out")
            os.mkdir(target)
            marker = os.path.join(target, "results.json")
            with open(marker, "w", encoding="utf-8") as handle:
                handle.write("keep")
            finished = subprocess.run([sys.executable, "-B", "-m", "mcp_lab", "demo", "--output", target],
                                      capture_output=True, cwd=REPO_ROOT, timeout=60)
            self.assertEqual(finished.returncode, 2)
            with open(marker, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), "keep")

    def test_exception_inside_a_session_still_reaps_the_child(self):
        with self.assertRaises(RuntimeError):
            with client_module.Session("normal") as session:
                session.discover(1)
                raise RuntimeError("interrupted")
        self.assertIsNotNone(session.process.returncode)

    def test_killed_client_leaves_no_running_server(self):
        script = ("import sys,time; sys.path.insert(0, sys.argv[1]); from mcp_lab.client import Session; "
                  "s = Session('normal'); print(s.process.pid, flush=True); time.sleep(60)")
        client = subprocess.Popen([sys.executable, "-B", "-I", "-c", script, REPO_ROOT], stdout=subprocess.PIPE)
        try:
            child_pid = int(client.stdout.readline())
            client.send_signal(signal.SIGKILL)
            client.wait(timeout=10)
        finally:
            client.stdout.close()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and _running(child_pid):
            time.sleep(0.05)
        self.assertFalse(_running(child_pid))


def _running(pid):
    try:
        with open("/proc/%d/stat" % pid, encoding="ascii") as handle:
            return handle.read().split(") ", 1)[1][0] not in "ZX"
    except (FileNotFoundError, ProcessLookupError):
        return False


if __name__ == "__main__":
    unittest.main()
