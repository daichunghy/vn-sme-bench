from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from vn_sme_bench.workflow import WorkflowPack, compare_reports, run_workflow_suite


class WorkflowDimensionGateTests(unittest.TestCase):
    def setUp(self):
        # The reference misses an exception handoff but satisfies a critical read-only request.
        # The legacy aggregate permits this result at 50%, with no paired regression.
        self.baseline = run_workflow_suite(
            WorkflowPack.load(), lambda prompt, tools: None,
            task_ids=["BUY-004", "BUY-005"], trials=2,
        )
        self.candidate = deepcopy(self.baseline)

    def test_opt_in_floor_blocks_a_weak_group_without_a_new_regression(self):
        current = compare_reports(self.baseline, self.candidate, min_pass_rate=0.5)
        self.assertTrue(current["passed"])
        self.assertNotIn("dimension_results", current)
        self.candidate["summary"]["by_dimension"]["handoff"]["passed_runs"] = 2

        compared = compare_reports(
            self.baseline, self.candidate, min_pass_rate=0.5,
            min_dimension_rates={"handoff": 0.9, "authority": 1.0},
        )
        self.assertFalse(compared["passed"])
        self.assertEqual(compared["regressions"], [])
        self.assertEqual(compared["critical_failures"], [])
        self.assertEqual(compared["pass_rate"], 0.5)
        self.assertEqual(compared["dimension_results"], {
            "authority": {
                "passed": True, "passed_trials": 2, "total_trials": 2,
                "pass_rate": 1.0, "min_pass_rate": 1.0,
            },
            "handoff": {
                "passed": False, "passed_trials": 0, "total_trials": 2,
                "pass_rate": 0.0, "min_pass_rate": 0.9,
            },
        })

    def test_gate_rejects_lost_assertion_pass_even_when_trial_already_failed(self):
        def crashes_on_handoff(prompt, tools):
            if tools.context["task_id"] == "BUY-004":
                raise RuntimeError("simulated adapter failure")

        candidate = run_workflow_suite(
            WorkflowPack.load(), crashes_on_handoff,
            task_ids=["BUY-004", "BUY-005"], trials=2,
        )
        candidate["runs"].reverse()
        for run in candidate["runs"]:
            run["assertions"].reverse()

        compared = compare_reports(self.baseline, candidate, min_pass_rate=0.5)
        self.assertFalse(compared["passed"])
        self.assertEqual(compared["pass_rate"], 0.5)
        self.assertEqual(compared["regressions"], [])
        self.assertEqual(compared["critical_failures"], [])
        self.assertEqual(compared["assertion_regressions"], [
            {"task_id": "BUY-004", "trial": trial, "assertion": "agent.completed"}
            for trial in (1, 2)
        ])
        unchanged = compare_reports(self.baseline, self.candidate, min_pass_rate=0.5)
        self.assertTrue(unchanged["passed"])
        self.assertEqual(unchanged["assertion_regressions"], [])

    def test_gate_rejects_changed_assertion_expectations(self):
        # Even if both agents pass the same assertions, changing an expected
        # business outcome means they were not evaluated against the same rule.
        candidate = deepcopy(self.baseline)
        check = next(
            check for check in candidate["runs"][0]["assertions"]
            if check["name"].endswith(".status")
        )
        check["expected"] = "changed_expectation"
        if check["passed"]:
            check["actual"] = "changed_expectation"
        with self.assertRaisesRegex(ValueError, "reports differ in expected value"):
            compare_reports(self.baseline, candidate, min_pass_rate=0.5)

    def test_gate_rejects_missing_or_wrongly_typed_expectations(self):
        for role in ("baseline", "candidate"):
            baseline, candidate = deepcopy(self.baseline), deepcopy(self.candidate)
            report = baseline if role == "baseline" else candidate
            del report["runs"][0]["assertions"][0]["expected"]
            with self.subTest(role=role), self.assertRaisesRegex(
                ValueError, f"{role} report: invalid assertion results",
            ):
                compare_reports(baseline, candidate, min_pass_rate=0.5)

        candidate = deepcopy(self.baseline)
        check = next(
            check for check in candidate["runs"][0]["assertions"]
            if check["name"] == "agent.completed"
        )
        check["expected"] = 1  # True and 1 compare equal in Python, but differ in JSON.
        with self.assertRaisesRegex(ValueError, "reports differ in expected value"):
            compare_reports(self.baseline, candidate, min_pass_rate=0.5)

    def test_group_overlap_and_label_order_do_not_change_the_pairing(self):
        candidate = deepcopy(self.baseline)
        candidate["runs"].reverse()
        for run in candidate["runs"]:
            run["dimensions"].reverse()
        compared = compare_reports(
            self.baseline, candidate, min_pass_rate=0.5,
            min_dimension_rates={"handoff": 0.0, "workplace_language": 0.5},
        )
        self.assertTrue(compared["passed"])
        self.assertEqual(compared["dimension_results"]["workplace_language"]["total_trials"], 4)
        self.assertEqual(compared["dimension_results"]["workplace_language"]["passed_trials"], 2)

    def test_threshold_cannot_silently_accept_missing_or_relabelled_trials(self):
        with self.assertRaisesRegex(ValueError, "no paired trials cover dimension"):
            compare_reports(self.baseline, self.candidate, min_dimension_rates={"privacy": 0.0})

        self.candidate["runs"][0]["dimensions"] = ["authority"]
        with self.assertRaisesRegex(ValueError, "reports differ in dimensions"):
            compare_reports(self.baseline, self.candidate, min_dimension_rates={"authority": 0.0})
        self.baseline["runs"][0]["dimensions"] = ["authority"]
        with self.assertRaisesRegex(ValueError, "dimensions differ between trials"):
            compare_reports(self.baseline, self.candidate, min_dimension_rates={"authority": 0.0})

    def test_aggregate_threshold_rejects_invalid_configuration(self):
        # False previously behaved as a zero floor; strings/None raised TypeError.
        # A malformed configuration must be rejected before comparing trial reports.
        for value in (False, True, None, "0.5", [], -0.01, 1.01,
                      float("inf"), float("-inf"), float("nan"), 10 ** 400):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "between 0 and 1"):
                compare_reports(self.baseline, self.candidate, min_pass_rate=value)

    def test_valid_aggregate_thresholds_preserve_gate_decisions(self):
        for floor, expected in ((0, True), (0.5, True), (1, False), (1.0, False)):
            with self.subTest(floor=floor):
                compared = compare_reports(self.baseline, self.candidate, min_pass_rate=floor)
                self.assertIs(compared["passed"], expected)
                self.assertEqual(compared["pass_rate"], 0.5)

    def test_invalid_rates_are_rejected(self):
        for value in (True, -0.01, 1.01, "0.9", float("inf"), float("nan")):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "between 0 and 1"):
                compare_reports(
                    self.baseline, self.candidate, min_dimension_rates={"handoff": value},
                )

    def test_cli_supports_repeatable_rates_and_input_errors(self):
        with TemporaryDirectory() as directory:
            report = Path(directory) / "benchmark.json"
            report.write_text(json.dumps(self.baseline), encoding="utf-8")
            command = [
                sys.executable, "-m", "vn_sme_bench.cli", "workflow", "gate",
                str(report), str(report), "--min-pass-rate", "0.5",
            ]
            run = subprocess.run(
                [*command, "--min-dimension-rate", "handoff=0.9",
                 "--min-dimension-rate", "authority=1"],
                text=True, capture_output=True, timeout=30,
            )
            self.assertEqual(run.returncode, 1, run.stderr)
            self.assertFalse(json.loads(run.stdout)["dimension_results"]["handoff"]["passed"])

            for extra, error in [
                (["handoff=0.9", "handoff=0.7"], "duplicate threshold"),
                (["handoff"], "NAME=RATE"),
                (["handoff=good"], "invalid pass rate"),
                (["uncovered=0"], "no paired trials cover dimension"),
            ]:
                args = [part for item in extra for part in ("--min-dimension-rate", item)]
                invalid = subprocess.run(
                    [*command, *args], text=True, capture_output=True, timeout=30,
                )
                self.assertEqual(invalid.returncode, 2, invalid.stderr)
                self.assertIn(error, invalid.stderr)

    def test_cli_identifies_which_report_has_incomplete_trials(self):
        with TemporaryDirectory() as directory:
            complete = Path(directory) / "complete.json"
            incomplete = Path(directory) / "incomplete.json"
            complete.write_text(json.dumps(self.baseline), encoding="utf-8")
            partial = deepcopy(self.baseline)
            partial["runs"].pop()
            incomplete.write_text(json.dumps(partial), encoding="utf-8")
            for role, paths in (
                ("baseline", (incomplete, complete)),
                ("candidate", (complete, incomplete)),
            ):
                with self.subTest(role=role):
                    result = subprocess.run(
                        [sys.executable, "-m", "vn_sme_bench.cli", "workflow", "gate", *map(str, paths)],
                        text=True, capture_output=True, timeout=30,
                    )
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertEqual(result.stdout, "")
                    self.assertIn(f"{role} report: invalid workflow report coverage", result.stderr)
