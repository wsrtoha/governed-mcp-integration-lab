"""Demonstrations run twice in clean directories and match the committed results byte for byte (T15)."""

import filecmp
import os
import subprocess
import sys
import tempfile
import unittest

from support import REPO_ROOT

COMMITTED = os.path.join(REPO_ROOT, "demo", "results")


class Demonstrations(unittest.TestCase):

    def test_two_runs_match_each_other_and_the_committed_copies(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            for workdir in (first, second):
                finished = subprocess.run([sys.executable, "-B", "-m", "mcp_lab", "demo", "--output",
                                           os.path.join(workdir, "out")], capture_output=True, cwd=workdir,
                                          env={"PYTHONPATH": REPO_ROOT}, timeout=120)
                self.assertEqual((finished.returncode, finished.stdout, finished.stderr), (0, b"", b""))
            for name in ("results.json", "summary.md"):
                self.assertTrue(filecmp.cmp(os.path.join(first, "out", name), os.path.join(second, "out", name),
                                            shallow=False))
                self.assertTrue(filecmp.cmp(os.path.join(first, "out", name), os.path.join(COMMITTED, name),
                                            shallow=False))


if __name__ == "__main__":
    unittest.main()
