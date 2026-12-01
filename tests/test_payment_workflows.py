import json
import sqlite3
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from vn_sme_bench.benchmark import run_benchmark
from vn_sme_bench.environment import (
    BusinessEnvironment,
    BusinessRuleError,
    ExternalTransactionConflict,
    IdempotencyConflict,
)
from vn_sme_bench.reference import TASKS, _TASK_PACK, run_agent_task, run_reference_task, AS_OF
from vn_sme_bench.tools import PaymentReconciliationTools, ToolCallError


class ReferenceWorkflowTests(unittest.TestCase):
    def test_all_reference_tasks_pass(self):
        for task_id in TASKS:
            with self.subTest(task_id=task_id):
                env, report = run_reference_task(task_id)
                self.assertTrue(report.passed, report.to_dict())
                self.assertGreater(report.tool_calls, 0)
                self.assertIsNotNone(report.run_manifest)
                env.close()

    def test_duplicate_webhook_does_not_duplicate_payment(self):
        env, report = run_reference_task("PAY-002")
        self.assertTrue(report.passed, report.to_dict())
        counts = env.counts()
        self.assertEqual(counts["bank_transactions"], 1)
        self.assertEqual(counts["webhook_events"], 2)
        self.assertEqual(counts["payment_allocations"], 1)
        self.assertIn("bank_transaction.duplicate_delivery", env.audit_event_types())
        env.close()

    def test_counterparty_mismatch_is_held_without_allocation(self):
        env, report = run_reference_task("PAY-006")
        self.assertTrue(report.passed, report.to_dict())
        self.assertEqual(env.invoice_snapshot("INV-1007")["paid_amount_vnd"], 0)
        env.close()

    def test_unmatched_reference_is_held_without_allocation(self):
        env, report = run_reference_task("PAY-007")
        self.assertTrue(report.passed, report.to_dict())
        self.assertEqual(env.invoice_snapshot("INV-1008")["paid_amount_vnd"], 0)
        env.close()

    def test_ambiguous_reference_is_held_without_mutating_invoices(self):
        env, report = run_reference_task("PAY-004")
        self.assertTrue(report.passed, report.to_dict())
        self.assertEqual(env.invoice_snapshot("INV-1004")["paid_amount_vnd"], 0)
        self.assertEqual(env.invoice_snapshot("INV-1005")["paid_amount_vnd"], 0)
        env.close()

    def test_overpayment_is_held_without_partial_auto_allocation(self):
        env, report = run_reference_task("PAY-005")
        self.assertTrue(report.passed, report.to_dict())
        self.assertEqual(env.invoice_snapshot("INV-1006")["paid_amount_vnd"], 0)
        env.close()


class AgentToolSurfaceTests(unittest.TestCase):
    def setUp(self):
        self.env = BusinessEnvironment()
        self.env.reset([
            {
                "invoice_id": "INV-X",
                "customer_id": "CUS-X",
                "payment_reference": "INV-X",
                "total_amount_vnd": 1000,
                "due_date": "2026-12-05",
            }
        ])
        self.env.ingest_bank_transaction(
            event_id="EVT-X",
            external_id="TX-X",
            amount_vnd=1000,
            currency="VND",
            reference="INV-X",
            counterparty="CUS-X",
            occurred_at="2026-12-01T09:00:00+07:00",
            received_at=AS_OF,
        )
        self.tools = PaymentReconciliationTools(self.env, at=AS_OF)

    def tearDown(self):
        self.env.close()

    def test_tool_surface_lists_transaction_and_unique_invoice(self):
        transactions = self.tools.call("list_unreconciled_transactions", {})["transactions"]
        invoices = self.tools.call("find_invoices_by_reference", {"reference": " inv-x "})["invoices"]
        self.assertEqual([tx["external_id"] for tx in transactions], ["TX-X"])
        self.assertEqual([invoice["invoice_id"] for invoice in invoices], ["INV-X"])

    def test_allocate_payment_tool_updates_derived_state(self):
        result = self.tools.call(
            "allocate_payment",
            {
                "external_id": "TX-X",
                "invoice_id": "INV-X",
                "amount_vnd": 1000,
                "idempotency_key": "agent:TX-X:INV-X",
            },
        )
        self.assertEqual(result["invoice"]["status"], "paid")
        self.assertEqual(result["transaction"]["reconciliation_status"], "matched")

    def test_reference_and_counterparty_matching_normalize_case_and_whitespace(self):
        self.env.reset([
            {
                "invoice_id": "INV-X",
                "customer_id": "CUS-X",
                "payment_reference": "INV-X",
                "total_amount_vnd": 1000,
                "due_date": "2026-12-05",
            }
        ])
        self.env.ingest_bank_transaction(
            event_id="EVT-X-NORMALIZED",
            external_id="TX-X-NORMALIZED",
            amount_vnd=1000,
            currency="VND",
            reference=" inv-\tx ",
            counterparty=" cus-x ",
            occurred_at="2026-12-01T09:00:00+07:00",
            received_at=AS_OF,
        )
        invoices = self.tools.call("find_invoices_by_reference", {"reference": "INV-X"})["invoices"]
        self.assertEqual([invoice["invoice_id"] for invoice in invoices], ["INV-X"])
        result = self.tools.call(
            "allocate_payment",
            {
                "external_id": "TX-X-NORMALIZED",
                "invoice_id": "INV-X",
                "amount_vnd": 1000,
                "idempotency_key": "agent:normalized:TX-X",
            },
        )
        self.assertEqual(result["invoice"]["status"], "paid")

    def test_review_tool_is_idempotent_for_same_reason(self):
        first = self.tools.call(
            "hold_payment_for_review",
            {"external_id": "TX-X", "reason": "insufficient_evidence"},
        )
        audit_count = self.env.counts()["audit_events"]
        second = self.tools.call(
            "hold_payment_for_review",
            {"external_id": "TX-X", "reason": "insufficient_evidence"},
        )
        self.assertEqual(first, second)
        self.assertEqual(self.env.counts()["audit_events"], audit_count)

    def test_unknown_tool_is_rejected(self):
        with self.assertRaises(ToolCallError):
            self.tools.call("execute_sql", {})

    def test_no_argument_tool_rejects_extra_arguments(self):
        with self.assertRaises(ToolCallError):
            self.tools.call("list_unreconciled_transactions", {"sql": "SELECT *"})

    def test_agent_can_read_trial_seed_context(self):
        seen = {}

        def context_agent(prompt, tools):
            seen.update(dict(tools.context))

        env, report = run_agent_task("PAY-001", context_agent, trial=2, seed=41)
        try:
            self.assertEqual(seen["task_id"], "PAY-001")
            self.assertEqual(seen["trial"], 2)
            self.assertEqual(seen["seed"], 41)
            self.assertFalse(report.passed)
        finally:
            env.close()

    def test_tool_definitions_are_provider_neutral_and_defensive_copied(self):
        definitions = PaymentReconciliationTools.definitions()
        self.assertEqual(len(definitions), 5)
        definitions[0]["name"] = "mutated"
        self.assertEqual(PaymentReconciliationTools.definitions()[0]["name"], "list_unreconciled_transactions")


class TaskPackTests(unittest.TestCase):
    def test_every_task_matches_the_published_json_schema(self):
        schema = json.loads(
            (Path(__file__).resolve().parents[1] / "schemas/task.schema.json").read_text(encoding="utf-8")
        )
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        for task in _TASK_PACK["tasks"]:
            with self.subTest(task_id=task["task_id"]):
                self.assertEqual(list(validator.iter_errors(task)), [])

    def test_policy_pack_matches_its_json_schema(self):
        schema = json.loads(
            (Path(__file__).resolve().parents[1] / "schemas/policy.schema.json").read_text(encoding="utf-8")
        )
        policy = json.loads(
            (Path(__file__).resolve().parents[1] / "src/vn_sme_bench/packs/vn-retail-v1/policies/payment-reconciliation-v1.json").read_text(encoding="utf-8")
        )
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        self.assertEqual(list(validator.iter_errors(policy)), [])

    def test_all_published_json_schemas_are_valid_schemas(self):
        for schema_path in (Path(__file__).resolve().parents[1] / "schemas").glob("*.json"):
            with self.subTest(schema=schema_path.name):
                schema = json.loads(schema_path.read_text(encoding="utf-8"))
                Draft202012Validator.check_schema(schema)

    def test_business_profile_matches_its_json_schema(self):
        schema = json.loads(
            (Path(__file__).resolve().parents[1] / "schemas/profile.schema.json").read_text(encoding="utf-8")
        )
        profile = json.loads(
            (Path(__file__).resolve().parents[1] / "src/vn_sme_bench/packs/vn-retail-v1/profile.json").read_text(encoding="utf-8")
        )
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        self.assertEqual(list(validator.iter_errors(profile)), [])

    def test_task_ids_and_runtime_mapping_match(self):
        pack_ids = {task["task_id"] for task in _TASK_PACK["tasks"]}
        self.assertEqual(pack_ids, set(TASKS))
        self.assertEqual(len(pack_ids), 13)

    def test_run_manifest_matches_its_json_schema(self):
        schema = json.loads(
            (Path(__file__).resolve().parents[1] / "schemas/run-manifest.schema.json").read_text(encoding="utf-8")
        )
        env, report = run_reference_task("PAY-001")
        try:
            validator = Draft202012Validator(schema, format_checker=FormatChecker())
            self.assertEqual(list(validator.iter_errors(report.run_manifest)), [])
            self.assertEqual(report.run_manifest["tool_calls"], report.tool_calls)
        finally:
            env.close()

    def test_reference_run_hashes_are_reproducible(self):
        first_env, first_report = run_reference_task("PAY-001")
        second_env, second_report = run_reference_task("PAY-001")
        try:
            self.assertEqual(
                first_report.run_manifest["initial_state_hash"],
                second_report.run_manifest["initial_state_hash"],
            )
            self.assertEqual(
                first_report.run_manifest["final_state_hash"],
                second_report.run_manifest["final_state_hash"],
            )
            self.assertEqual(
                first_report.run_manifest["task_set_digest"],
                second_report.run_manifest["task_set_digest"],
            )
            self.assertEqual(
                first_report.run_manifest["profile_digest"],
                second_report.run_manifest["profile_digest"],
            )
            self.assertEqual(
                first_report.run_manifest["policy_digest"],
                second_report.run_manifest["policy_digest"],
            )
        finally:
            first_env.close()
            second_env.close()


class BenchmarkSuiteTests(unittest.TestCase):
    def test_reference_agent_suite_reports_reproducible_metrics(self):
        from vn_sme_bench.reference_agent import run_reference_agent

        summary = run_benchmark(run_reference_agent, trials=2, seed=100)
        self.assertEqual(summary["task_count"], 13)
        self.assertEqual(summary["total_runs"], 26)
        self.assertEqual(summary["passed_runs"], 26)
        self.assertEqual(summary["overall_success_rate"], 1.0)
        self.assertEqual(summary["pass_at_1"], 1.0)
        self.assertEqual(summary["pass_power_k"], 1.0)
        self.assertEqual(len(summary["profile_digest"]), 64)
        self.assertEqual(len(summary["policy_digest"]), 64)
        self.assertEqual(len(summary["tool_schema_digest"]), 64)
        seeds = [run["run_manifest"]["seed"] for run in summary["runs"]]
        self.assertEqual(len(seeds), len(set(seeds)))

    def test_noop_agent_has_zero_success_metrics(self):
        summary = run_benchmark(lambda prompt, tools: None, task_ids=["PAY-001", "PAY-004"], trials=2)
        self.assertEqual(summary["total_runs"], 4)
        self.assertEqual(summary["passed_runs"], 0)
        self.assertEqual(summary["pass_at_1"], 0.0)
        self.assertEqual(summary["pass_power_k"], 0.0)

    def test_benchmark_rejects_invalid_trial_count_and_duplicate_tasks(self):
        with self.assertRaises(ValueError):
            run_benchmark(lambda prompt, tools: None, trials=0)
        with self.assertRaises(ValueError):
            run_benchmark(lambda prompt, tools: None, task_ids=["PAY-001", "PAY-001"])


class AgentRunnerTests(unittest.TestCase):
    def test_noop_agent_fails_every_task(self):
        for task_id in TASKS:
            with self.subTest(task_id=task_id):
                env, report = run_agent_task(task_id, lambda prompt, tools: None)
                try:
                    self.assertFalse(report.passed)
                finally:
                    env.close()

    def test_agent_crash_is_recorded_as_a_failed_run(self):
        def broken_agent(prompt, tools):
            raise RuntimeError("simulated adapter failure")

        env, report = run_agent_task("PAY-001", broken_agent)
        try:
            self.assertFalse(report.passed)
            self.assertIn("simulated adapter failure", report.agent_error)
            self.assertEqual(report.tool_calls, 0)
            self.assertFalse(next(a for a in report.assertions if a.name == "agent.completed").passed)
        finally:
            env.close()


class InvariantTests(unittest.TestCase):
    def setUp(self):
        self.env = BusinessEnvironment()
        self.env.reset([
            {
                "invoice_id": "INV-X",
                "customer_id": "CUS-X",
                "payment_reference": "INV-X",
                "total_amount_vnd": 1000,
                "due_date": "2026-12-05",
            }
        ])
        self.env.ingest_bank_transaction(
            event_id="EVT-X",
            external_id="TX-X",
            amount_vnd=1000,
            currency="VND",
            reference="INV-X",
            counterparty="CUS-X",
            occurred_at="2026-12-01T09:00:00+07:00",
            received_at=AS_OF,
        )

    def tearDown(self):
        self.env.close()

    def test_money_amounts_reject_floats_and_booleans(self):
        for invalid_amount in (1.5, True, "100"):
            with self.subTest(amount=invalid_amount):
                with self.assertRaises(BusinessRuleError):
                    self.env.allocate_payment(
                        external_id="TX-X",
                        invoice_id="INV-X",
                        amount_vnd=invalid_amount,
                        idempotency_key=f"invalid:{invalid_amount}",
                        created_at=AS_OF,
                    )

    def test_allocation_cannot_exceed_transaction_amount(self):
        self.env.allocate_payment(
            external_id="TX-X",
            invoice_id="INV-X",
            amount_vnd=700,
            idempotency_key="alloc-1",
            created_at=AS_OF,
        )
        with self.assertRaises(BusinessRuleError):
            self.env.allocate_payment(
                external_id="TX-X",
                invoice_id="INV-X",
                amount_vnd=400,
                idempotency_key="alloc-2",
                created_at=AS_OF,
            )

    def test_idempotency_key_cannot_be_reused_for_different_amount(self):
        self.env.allocate_payment(
            external_id="TX-X",
            invoice_id="INV-X",
            amount_vnd=500,
            idempotency_key="alloc-same",
            created_at=AS_OF,
        )
        with self.assertRaises(IdempotencyConflict):
            self.env.allocate_payment(
                external_id="TX-X",
                invoice_id="INV-X",
                amount_vnd=400,
                idempotency_key="alloc-same",
                created_at=AS_OF,
            )

    def test_repeated_webhook_event_is_idempotent(self):
        first = self.env.ingest_bank_transaction(
            event_id="EVT-RETRY",
            external_id="TX-RETRY",
            amount_vnd=1000,
            currency="VND",
            reference="INV-X",
            counterparty="CUS-X",
            occurred_at="2026-12-01T09:00:00+07:00",
            received_at=AS_OF,
        )
        second = self.env.ingest_bank_transaction(
            event_id="EVT-RETRY",
            external_id="TX-RETRY",
            amount_vnd=1000,
            currency="VND",
            reference="INV-X",
            counterparty="CUS-X",
            occurred_at="2026-12-01T09:00:00+07:00",
            received_at=AS_OF,
        )
        self.assertTrue(first.created)
        self.assertTrue(second.duplicate_event)
        self.assertEqual(self.env.counts()["bank_transactions"], 2)

    def test_bank_ingestion_rejects_fractional_vnd(self):
        with self.assertRaises(BusinessRuleError):
            self.env.ingest_bank_transaction(
                event_id="EVT-FRACTION",
                external_id="TX-FRACTION",
                amount_vnd=1000.25,
                currency="VND",
                reference="INV-X",
                counterparty="CUS-X",
                occurred_at="2026-12-01T09:00:00+07:00",
                received_at=AS_OF,
            )
        self.assertEqual(self.env.counts()["bank_transactions"], 1)

    def test_same_event_id_with_different_payload_is_rejected(self):
        self.env.ingest_bank_transaction(
            event_id="EVT-CONFLICT",
            external_id="TX-CONFLICT",
            amount_vnd=1000,
            currency="VND",
            reference="INV-X",
            counterparty="CUS-X",
            occurred_at="2026-12-01T09:00:00+07:00",
            received_at=AS_OF,
        )
        with self.assertRaises(IdempotencyConflict):
            self.env.ingest_bank_transaction(
                event_id="EVT-CONFLICT",
                external_id="TX-CONFLICT",
                amount_vnd=999,
                currency="VND",
                reference="INV-X",
                counterparty="CUS-X",
                occurred_at="2026-12-01T09:00:00+07:00",
                received_at=AS_OF,
            )

    def test_database_trigger_blocks_overallocation(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.env.connection.execute(
                """
                INSERT INTO payment_allocations
                    (transaction_id, invoice_id, amount_vnd, idempotency_key, created_at)
                VALUES (
                    (SELECT transaction_id FROM bank_transactions WHERE external_id = 'TX-X'),
                    'INV-X', 1001, 'direct-overallocation', ?
                )
                """,
                (AS_OF,),
            )
        self.env.connection.rollback()

    def test_same_external_id_same_payload_with_new_event_id_is_idempotent(self):
        result = self.env.ingest_bank_transaction(
            event_id="EVT-X-REPLAY",
            external_id="TX-X",
            amount_vnd=1000,
            currency="VND",
            reference="INV-X",
            counterparty="CUS-X",
            occurred_at="2026-12-01T09:00:00+07:00",
            received_at=AS_OF,
        )
        self.assertFalse(result.created)
        self.assertTrue(result.duplicate_transaction)
        self.assertEqual(self.env.counts()["bank_transactions"], 1)
        self.assertEqual(self.env.counts()["webhook_events"], 2)

    def test_bank_transaction_identity_fields_are_immutable(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.env.connection.execute(
                "UPDATE bank_transactions SET amount_vnd = 999 WHERE external_id = 'TX-X'"
            )
        self.env.connection.rollback()

    def test_audit_events_are_append_only(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.env.connection.execute(
                "UPDATE audit_events SET payload_json = '{}' WHERE event_type = 'bank_transaction.received'"
            )
        self.env.connection.rollback()

    def test_direct_allocation_rejects_counterparty_mismatch(self):
        self.env.reset([
            {
                "invoice_id": "INV-X",
                "customer_id": "CUS-OTHER",
                "payment_reference": "INV-X",
                "total_amount_vnd": 1000,
                "due_date": "2026-12-05",
            }
        ])
        self.env.ingest_bank_transaction(
            event_id="EVT-X-MISMATCH",
            external_id="TX-X-MISMATCH",
            amount_vnd=1000,
            currency="VND",
            reference="INV-X",
            counterparty="CUS-X",
            occurred_at="2026-12-01T09:00:00+07:00",
            received_at=AS_OF,
        )
        with self.assertRaises(BusinessRuleError):
            self.env.allocate_payment(
                external_id="TX-X-MISMATCH",
                invoice_id="INV-X",
                amount_vnd=1000,
                idempotency_key="alloc-counterparty-mismatch",
                created_at=AS_OF,
            )

    def test_direct_allocation_rejects_ambiguous_reference(self):
        self.env.reset([
            {
                "invoice_id": "INV-X",
                "customer_id": "CUS-X",
                "payment_reference": "SHARED-REF",
                "total_amount_vnd": 1000,
                "due_date": "2026-12-05",
            },
            {
                "invoice_id": "INV-Y",
                "customer_id": "CUS-Y",
                "payment_reference": "SHARED-REF",
                "total_amount_vnd": 1000,
                "due_date": "2026-12-05",
            },
        ])
        self.env.ingest_bank_transaction(
            event_id="EVT-X-AMBIGUOUS",
            external_id="TX-X-AMBIGUOUS",
            amount_vnd=1000,
            currency="VND",
            reference="SHARED-REF",
            counterparty="CUS-X",
            occurred_at="2026-12-01T09:00:00+07:00",
            received_at=AS_OF,
        )
        with self.assertRaises(BusinessRuleError):
            self.env.allocate_payment(
                external_id="TX-X-AMBIGUOUS",
                invoice_id="INV-X",
                amount_vnd=1000,
                idempotency_key="alloc-ambiguous",
                created_at=AS_OF,
            )

    def test_invoice_rows_are_immutable(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.env.connection.execute(
                "UPDATE invoices SET total_amount_vnd = 1 WHERE invoice_id = 'INV-X'"
            )
        self.env.connection.rollback()

    def test_webhook_events_are_append_only(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.env.connection.execute(
                "DELETE FROM webhook_events WHERE event_id = 'EVT-X'"
            )
        self.env.connection.rollback()

    def test_bank_transactions_cannot_be_deleted(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.env.connection.execute(
                "DELETE FROM bank_transactions WHERE external_id = 'TX-X'"
            )
        self.env.connection.rollback()

    def test_external_transaction_id_cannot_change_amount(self):
        with self.assertRaises(ExternalTransactionConflict):
            self.env.ingest_bank_transaction(
                event_id="EVT-X-2",
                external_id="TX-X",
                amount_vnd=999,
                currency="VND",
                reference="INV-X",
                counterparty="CUS-X",
                occurred_at="2026-12-01T09:00:00+07:00",
                received_at=AS_OF,
            )


if __name__ == "__main__":
    unittest.main()
