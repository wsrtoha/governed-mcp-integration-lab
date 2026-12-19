"""Public text must agree with the code, the oracle and the committed results (T16).

A document can state the same fact twice, and a correction to one copy leaves
the other stale. These checks compare every count and code the documents state
with what the repository holds.
"""

import ast
import json
import os
import re
import unittest

from support import REPO_ROOT

from mcp_lab import __version__, contract


def read(*parts):
    with open(os.path.join(REPO_ROOT, *parts), encoding="utf-8") as handle:
        return handle.read()


def method_names():
    names = []
    for name in sorted(os.listdir(os.path.join(REPO_ROOT, "tests"))):
        if name.startswith("test_") and name.endswith(".py"):
            names += [node.name for node in ast.walk(ast.parse(read("tests", name)))
                      if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")]
    return names


class Documents(unittest.TestCase):

    def test_readme_diagram_matches_its_source(self):
        block = read("README.md").split("```mermaid\n", 1)[1].split("```", 1)[0]
        self.assertEqual(block, read("architecture", "components.mmd"))

    def test_readme_excerpt_and_totals_match_the_committed_summary(self):
        readme, summary = read("README.md"), read("demo", "results", "summary.md")
        excerpt = readme.split("Excerpt from the committed", 1)[1].split("\n\n", 2)[1]
        rows = [row for row in excerpt.splitlines() if row.startswith("| ") and not row.startswith(("| ---", "| scenario"))]
        self.assertEqual(len(rows), 4)
        for row in rows:
            self.assertIn(row, summary)
        totals = re.search(r"(\d+) PASS, (\d+) FAIL, (\d+) LIMITATION", summary).groups()
        self.assertIn("Full run: %s PASS, %s FAIL, %s LIMITATION." % totals, readme)
        self.assertIn("`%s PASS, %s FAIL, %s LIMITATION`" % totals, read("docs", "demo-guide.md"))
        scenarios = len(json.loads(read("demo", "expected.json"))["scenarios"])
        self.assertEqual(scenarios, 11)
        self.assertIn("in eleven scenarios", readme)

    def test_counts_stated_in_coverage_document(self):
        coverage = read("docs", "test-coverage.md")
        total = len(method_names())
        self.assertIn("%d test methods" % total, coverage)
        rows = re.findall(r"^\| CPython [^|]+\| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$", coverage, re.M)
        self.assertEqual(len(rows), 4)
        for methods, passed, skipped, warnings in rows:
            self.assertEqual((int(methods), int(passed) + int(skipped), int(warnings)), (total, total, 0))
        oracle = json.loads(read("tests", "oracle", "acceptance-oracle-v1.0.json"))
        self.assertIn("%d wire cases" % len(oracle["cases"]), coverage)
        self.assertIn("oracle of %d wire cases" % len(oracle["cases"]), read("README.md"))

    def test_codes_and_tools_are_documented(self):
        text = read("docs", "contract.md")
        for code, message in contract.MESSAGES.items():
            self.assertIn("`%d %s`" % (code, message), text)
        for decision in contract.DECISIONS:
            self.assertIn("`%s`" % decision, text)
        for tool in contract.CATALOG:
            self.assertIn("| `%s` | %s |" % (tool["name"], tool["description"]), text)
        from mcp_lab import client
        for name in ("TIMEOUT", "BAD_REPLY", "UNEXPECTED_OUTPUT", "CHILD_EXITED", "OUTPUT_LIMIT", "REQUEST_LIMIT",
                     "CONTRACT_MISMATCH"):
            self.assertIn("`%s`" % getattr(client, name), text)

    def test_requirements_matrix_names_only_real_tests_and_covers_every_requirement(self):
        matrix = read("docs", "requirements-to-tests.md")
        named = set(re.findall(r"`(test_[a-z0-9_]+)`", matrix))
        self.assertEqual(named, set(method_names()))
        for number in range(1, 13):
            self.assertRegex(matrix, r"\| R%02d " % number)

    def test_version_and_license(self):
        self.assertEqual(__version__, "0.1.0")
        self.assertEqual(contract.SERVER_VERSION, __version__)
        self.assertIn("Version 2.0, January 2004", read("LICENSE"))

    def test_no_web_address_outside_the_license(self):
        for folder, _dirs, files in os.walk(REPO_ROOT):
            if ".git" in folder.split(os.sep):
                continue
            for name in files:
                path = os.path.join(folder, name)
                if os.path.relpath(path, REPO_ROOT) == "LICENSE" or not name.endswith((".md", ".py", ".mmd", ".yml", ".json")):
                    continue
                with open(path, encoding="utf-8") as handle:
                    self.assertNotRegex(handle.read(), "http" + "s?://", path)


if __name__ == "__main__":
    unittest.main()
