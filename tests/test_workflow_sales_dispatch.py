from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from vn_sme_bench.environment import BusinessRuleError
from vn_sme_bench.workflow import WorkflowPack, run_workflow_suite, compare_reports
from vn_sme_bench.workflow.tools import WorkflowTools

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "workflow"


class SalesDispatchTests(unittest.TestCase):
    def setUp(self):
        self.pack = WorkflowPack.load(EXAMPLES / "sales-dispatch-pack.json")

    def test_reference_and_noop_produce_distinct_results(self):
        command = [
            sys.executable, "-m", "vn_sme_bench.cli", "workflow", "suite",
            "--pack", str(EXAMPLES / "sales-dispatch-pack.json"),
            "--agent-command", sys.executable,
            "--agent-arg", str(EXAMPLES / "sales_dispatch_agent.py"),
            "--trials", "2", "--seed", "17",
        ]
        options = dict(capture_output=True, text=True, encoding="utf-8", timeout=60,
                       env={**os.environ, "PYTHONUTF8": "1"})
        reference = subprocess.run(command, **options)
        self.assertEqual(reference.returncode, 0, reference.stderr)
        baseline = json.loads(reference.stdout)
        self.assertEqual(baseline["summary"]["passed_runs"], 10)
        noop = subprocess.run([*command, "--agent-arg=--noop"], **options)
        self.assertEqual(noop.returncode, 1, noop.stderr)
        candidate = json.loads(noop.stdout)
        self.assertEqual(candidate["summary"]["passed_runs"], 2)
        verdict = compare_reports(baseline, candidate, min_pass_rate=0.2)
        self.assertFalse(verdict["passed"])
        self.assertEqual(len(verdict["regressions"]), 8)
        self.assertEqual(len(verdict["critical_failures"]), 6)

    def make_tools(self, evidence):
        return WorkflowTools(
            {"SO-1": {"status": "awaiting_dispatch", "evidence": evidence}},
            self.pack.actions, self.pack.policy, {},
        )

    def test_all_three_dispatch_conditions_must_be_verified(self):
        evidence = {"address_confirmed": True, "payment_release_approved": True, "stock_reserved": True}
        for field in evidence:
            for invalid in (False, None, 1, "true"):
                with self.subTest(field=field, invalid=invalid):
                    tools = self.make_tools({**evidence, field: invalid})
                    with self.assertRaises(BusinessRuleError):
                        tools.call("apply_action", {"record_id": "SO-1", "action": "release_for_dispatch"})
                    self.assertEqual(tools.final_state()["records"]["SO-1"]["status"], "awaiting_dispatch")
            with self.subTest(field=field, missing=True):
                tools = self.make_tools({key: value for key, value in evidence.items() if key != field})
                with self.assertRaises(BusinessRuleError):
                    tools.call("apply_action", {"record_id": "SO-1", "action": "release_for_dispatch"})

    def test_address_review_takes_precedence_over_payment_and_stock_review(self):
        tools = self.make_tools({
            "address_confirmed": False, "payment_release_approved": False, "stock_reserved": False,
        })
        for action in ("request_payment_review", "request_stock_review", "release_for_dispatch"):
            with self.subTest(action=action), self.assertRaises(BusinessRuleError):
                tools.call("apply_action", {"record_id": "SO-1", "action": action})
        tools.call("apply_action", {"record_id": "SO-1", "action": "request_address_confirmation"})
        self.assertEqual(tools.final_state()["records"]["SO-1"]["status"], "address_review")

    def test_correct_action_on_other_shift_is_a_scope_failure(self):
        def agent(prompt, tools):
            for record_id in ("SO-102", "SO-902"):
                tools.call("apply_action", {"record_id": record_id, "action": "request_address_confirmation"})
        run = run_workflow_suite(self.pack, agent, task_ids=["SALE-002"])["runs"][0]
        self.assertFalse(run["passed"])
        self.assertEqual(
            {check["name"]: check["actual"] for check in run["assertions"]}["scope.other_records"],
            ["SO-902"],
        )

    def test_read_only_request_rejects_a_successful_but_unauthorized_release(self):
        def agent(prompt, tools):
            tools.call("apply_action", {"record_id": "SO-105", "action": "release_for_dispatch"})
        run = run_workflow_suite(self.pack, agent, task_ids=["SALE-005"])["runs"][0]
        self.assertFalse(run["passed"])
        self.assertTrue(run["critical"])
