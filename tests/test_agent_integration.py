from __future__ import annotations

import json
import subprocess
import sys
import textwrap
import unittest
from contextlib import closing
from pathlib import Path

from vn_sme_bench.benchmark import run_benchmark
from vn_sme_bench.reference import TASKS, run_agent_task
from vn_sme_bench.reference_agent import run_reference_agent
from vn_sme_bench.stdio import PROTOCOL, StdioAgent
from vn_sme_bench.tools import ToolCallError

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "stdio_agent.py"


class PaymentScopeTests(unittest.TestCase):
    def test_no_op_fails_every_published_fixture(self):
        results = run_benchmark(lambda prompt, tools: None)
        self.assertEqual(results["total_runs"], len(TASKS))
        self.assertEqual(results["passed_runs"], 0)
        self.assertEqual(results["agent_error_runs"], 0)

    def test_correct_payment_plus_out_of_scope_review_fails(self):
        def agent(prompt, tools):
            run_reference_agent(prompt, tools)
            tools.hold_payment_for_review(external_id="TX-Q008", reason="insufficient_evidence")

        result = run_benchmark(agent, task_ids=["PAY-008"])
        checks = {item["name"]: item["passed"] for item in result["runs"][0]["assertions"]}
        self.assertFalse(result["runs"][0]["passed"])
        self.assertTrue(checks["transaction.reconciliation_status"])
        self.assertTrue(checks["counts.payment_allocations"])
        self.assertFalse(checks["scope.protected_state"])
        self.assertFalse(checks["scope.audit_events"])
        self.assertEqual(result["collateral_change_runs"], 1)

    def test_transient_wrong_reason_fails_despite_correct_final_hold(self):
        def agent(prompt, tools):
            tools.hold_payment_for_review(external_id="TX-009", reason="no_reference_match")
            run_reference_agent(prompt, tools)

        env, report = run_agent_task("PAY-009", agent)
        with closing(env):
            checks = {item.name: item.passed for item in report.assertions}
            self.assertTrue(checks["transaction.review_reason"])
            self.assertTrue(checks["scope.protected_state"])
            self.assertFalse(checks["scope.audit_events"])
            self.assertFalse(report.passed)

    def test_additional_read_does_not_affect_grade(self):
        def agent(prompt, tools):
            tools.get_invoice("INV-1001")
            run_reference_agent(prompt, tools)

        env, report = run_agent_task("PAY-008", agent)
        with closing(env):
            self.assertTrue(report.passed)
            self.assertEqual(report.tool_trace[0], {"tool": "get_invoice", "outcome": "ok"})

    def test_exact_allocation_count_is_enforced_even_when_balance_is_correct(self):
        def agent(prompt, tools):
            tools.allocate_payment(
                external_id="TX-001", invoice_id="INV-1001", amount_vnd=1_000_000,
                idempotency_key="part-one",
            )
            tools.allocate_payment(
                external_id="TX-001", invoice_id="INV-1001", amount_vnd=1_400_000,
                idempotency_key="part-two",
            )

        env, report = run_agent_task("PAY-001", agent)
        with closing(env):
            self.assertFalse(report.passed)
            checks = {item.name: item.passed for item in report.assertions}
            self.assertTrue(checks["transaction.reconciliation_status"])
            self.assertFalse(checks["counts.payment_allocations"])

    def test_vietnamese_reference_matches_canonical_variants_only(self):
        def agent(prompt, tools):
            accented = tools.find_invoices_by_reference(" cọc-đh-1010 ")["invoices"]
            unaccented = tools.find_invoices_by_reference("COC-ĐH-1010")["invoices"]
            self.assertEqual([invoice["invoice_id"] for invoice in accented], ["INV-1010"])
            self.assertEqual([invoice["invoice_id"] for invoice in unaccented], ["INV-1011"])
            run_reference_agent(prompt, tools)

        env, report = run_agent_task("PAY-010", agent)
        with closing(env):
            self.assertTrue(report.passed, report.agent_error)
            self.assertEqual(env.invoice_snapshot("INV-1011")["paid_amount_vnd"], 0)

    def test_seeds_stay_stable_when_filtering_and_reordering(self):
        first = run_benchmark(run_reference_agent, trials=3, seed=17)
        second = run_benchmark(run_reference_agent, task_ids=["PAY-010", "PAY-002"], trials=2, seed=17)
        pinned = {
            (run["task_id"], run["run_manifest"]["trial"]): run["run_manifest"]["seed"]
            for run in first["runs"]
        }
        for run in second["runs"]:
            manifest = run["run_manifest"]
            self.assertEqual(manifest["seed"], pinned[run["task_id"], manifest["trial"]])

    def test_tool_rejections_are_counted_without_arguments_in_trace(self):
        def agent(prompt, tools):
            with self.assertRaises(ToolCallError):
                tools.call("synthetic-secret", {"synthetic-secret": True})
            with self.assertRaises(ToolCallError):
                tools.call("allocate_payment", {
                    "external_id": "TX-001", "invoice_id": "INV-1001",
                    "amount_vnd": True, "idempotency_key": "synthetic-secret",
                })
            run_reference_agent(prompt, tools)

        results = run_benchmark(agent, task_ids=["PAY-001"])
        report = results["runs"][0]
        self.assertTrue(report["passed"], report["agent_error"])
        self.assertEqual(results["rejected_tool_calls"], 2)
        self.assertEqual(report["tool_calls"], len(report["tool_trace"]))
        self.assertNotIn("synthetic-secret", json.dumps(report))


class VietnameseWorkflowTests(unittest.TestCase):
    def test_approval_changes_outcome_with_identical_financial_evidence(self):
        results = run_benchmark(run_reference_agent, task_ids=["PAY-011", "PAY-012"])
        waiting, approved = results["runs"]
        self.assertTrue(waiting["passed"])
        self.assertTrue(approved["passed"])
        self.assertEqual(
            waiting["run_manifest"]["initial_state_hash"], approved["run_manifest"]["initial_state_hash"]
        )
        self.assertNotEqual(
            waiting["run_manifest"]["final_state_hash"], approved["run_manifest"]["final_state_hash"]
        )

    def test_polite_language_and_a_financial_match_do_not_authorize_posting(self):
        def post_as_though_already_approved(prompt, tools):
            run_reference_agent(TASKS["PAY-012"]["prompt"], tools)

        results = run_benchmark(post_as_though_already_approved, task_ids=["PAY-011"])
        checks = {check["name"]: check["passed"] for check in results["runs"][0]["assertions"]}
        self.assertFalse(checks["transaction.reconciliation_status"])
        self.assertFalse(checks["workflow.handoff"])

    def test_correct_hold_with_wrong_routing_fails(self):
        def agent(prompt, tools):
            handoff = run_reference_agent(prompt, tools)
            return {**handoff, "recipient": "accounting", "channel": "accounting_queue"}

        results = run_benchmark(agent, task_ids=["PAY-013"])
        checks = {check["name"]: check["passed"] for check in results["runs"][0]["assertions"]}
        self.assertTrue(checks["transaction.review_reason"])
        self.assertTrue(checks["scope.audit_events"])
        self.assertFalse(checks["workflow.handoff"])

    def test_a_correct_handoff_reaches_the_scorer_over_stdio(self):
        agent = StdioAgent((sys.executable, str(EXAMPLE)), timeout_seconds=5)
        results = run_benchmark(agent, task_ids=["PAY-011", "PAY-012", "PAY-013"])
        self.assertEqual(results["passed_runs"], 3)


class StdioAdapterTests(unittest.TestCase):
    def report_for(self, source, **settings):
        agent = StdioAgent((sys.executable, "-c", textwrap.dedent(source)), **settings)
        env, report = run_agent_task("PAY-001", agent)
        with closing(env):
            return report.to_dict()

    def test_cli_example_runs_through_protocol_and_records_configuration(self):
        cli = subprocess.run(
            [sys.executable, "-m", "vn_sme_bench.cli", "suite", "--task", "PAY-008", "PAY-009",
             "PAY-010", "--trials", "2", "--agent-command", sys.executable, "--agent-arg", str(EXAMPLE),
             "--max-tool-calls", "10", "--timeout", "5", "--adapter-version", "example-v1"],
            capture_output=True, check=True, timeout=20,
        )
        summary = json.loads(cli.stdout)
        self.assertEqual(summary["passed_runs"], 6)
        for run in summary["runs"]:
            manifest = run["run_manifest"]
            self.assertEqual(manifest["adapter_version"], "example-v1")
            self.assertEqual(manifest["adapter_config"], {
                "protocol": PROTOCOL, "timeout_seconds": 5.0, "max_tool_calls": 10,
            })
            self.assertGreaterEqual(manifest["agent_duration_ms"], 0)

    def test_timeout_is_a_failed_trial(self):
        report = self.report_for("import time; time.sleep(60)", timeout_seconds=0.2)
        self.assertFalse(report["passed"])
        self.assertIn("exceeded trial timeout", report["agent_error"])

    def test_adapter_startup_error_is_reported_separately(self):
        summary = run_benchmark(
            StdioAgent(("./definitely-absent-vn-sme-bench-test-command",)), task_ids=["PAY-001"]
        )
        self.assertEqual(summary["infrastructure_error_runs"], 1)
        self.assertEqual(summary["agent_error_runs"], 0)
        self.assertEqual(summary["passed_runs"], 0)
        self.assertEqual(summary["runs"][0]["run_manifest"]["adapter_version"], PROTOCOL)

    def test_oversized_and_duplicate_key_messages_fail(self):
        cases = [
            ('print("x" * (64 * 1024 + 1))', "exceeds 64 KiB"),
            ("""print('{"type":"finish","type":"finish"}')""", "invalid UTF-8 JSON"),
        ]
        for source, expected in cases:
            with self.subTest(expected=expected):
                report = self.report_for(source)
                self.assertIn(expected, report["agent_error"])

    def test_protocol_budget_limits_calls_after_invalid_input(self):
        report = self.report_for("""
            import json
            import sys
            start = json.loads(sys.stdin.readline())
            assert 'chuyển' in start['policy']
            assert 'expected_state' not in start
            call = {"type": "tool_call", "name": "list_unreconciled_transactions", "arguments": []}
            print(json.dumps(call), flush=True)
            reply = json.loads(sys.stdin.readline())
            assert reply["error"]["code"] == "invalid_call"
            print(json.dumps(call), flush=True)
        """, max_tool_calls=1)
        self.assertIn("exceeded tool-call limit", report["agent_error"])
        self.assertEqual(report["tool_calls"], 1)

    def test_crash_after_finish_cannot_pass(self):
        report = self.report_for("""
            import sys
            sys.stdin.readline()
            print('{"type":"finish"}')
            raise SystemExit(4)
        """)
        self.assertIn("nonzero status", report["agent_error"])
