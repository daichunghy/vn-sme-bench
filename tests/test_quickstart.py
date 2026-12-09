"""Keep the Quickstart's reported results tied to real offline evaluations."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]


class QuickstartTests(unittest.TestCase):
    def test_readme_results_match_real_offline_reports(self):
        executable = shutil.which("vn-sme-bench")
        self.assertIsNotNone(executable, "Install the package before running Quickstart tests")
        env = {**os.environ, "PYTHONUTF8": "1"}

        def run(*args, status=0):
            result = subprocess.run(
                [executable, "workflow", *args],
                cwd=ROOT,
                env=env,
                capture_output=True,
                encoding="utf-8",
                timeout=60,
            )
            self.assertEqual(result.returncode, status, result.stdout + result.stderr)
            return result.stdout

        with TemporaryDirectory() as directory:
            workspace = Path(directory)
            baseline = workspace / "baseline.json"
            candidate = workspace / "candidate.json"
            validated = json.loads(run("validate"))
            self.assertEqual(len(validated["tasks"]), 6)

            suite = (
                "suite", "--trials", "3", "--seed", "17",
                "--agent-command", sys.executable,
                "--agent-arg", "examples/workflow/reference_agent.py",
            )
            baseline.write_text(run(*suite), encoding="utf-8")
            self_gate = json.loads(run("gate", str(baseline), str(baseline)))
            self.assertTrue(self_gate["passed"])

            candidate.write_text(run(*suite, "--agent-arg=--noop", status=1), encoding="utf-8")
            gate = json.loads(run("gate", str(baseline), str(candidate), status=1))
            self.assertFalse(gate["passed"])
            self.assertEqual(len(gate["regressions"]), 15)
            self.assertEqual(len(gate["assertion_regressions"]), 30)
            self.assertEqual(len(gate["critical_failures"]), 12)

            # Execute the published reader against the actual reports, not a
            # fixture that could mask a change to the report format.
            readme = (ROOT / "README.md").read_text(encoding="utf-8")
            section = readme.split("### Read the result\n", 1)[1]
            reader = section.split("python - <<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
            expected = section.split("Expected output for this Quickstart:\n\n```text\n", 1)[1]
            expected = expected.split("\n```", 1)[0]
            output = subprocess.run(
                [sys.executable, "-c", reader],
                cwd=workspace,
                env=env,
                capture_output=True,
                encoding="utf-8",
                timeout=30,
            )
            self.assertEqual(output.returncode, 0, output.stderr)
            self.assertEqual(output.stdout.rstrip("\n"), expected)


if __name__ == "__main__":
    unittest.main()
