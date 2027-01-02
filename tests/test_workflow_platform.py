from __future__ import annotations

from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from vn_sme_bench.environment import BusinessRuleError
from vn_sme_bench.workflow import WorkflowPack, compare_reports, run_workflow_suite
from vn_sme_bench.workflow.http_bridge import _checked_url

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "workflow"


def approval_agent(prompt, tools):
    tools.call("apply_action", {"record_id": "PR-101", "action": "queue_for_approval"})


def cli(*args, env=None):
    return subprocess.run(
        [sys.executable, "-m", "vn_sme_bench.cli", *args],
        capture_output=True, text=True, timeout=30, env=env,
    )


class WorkflowPackTests(unittest.TestCase):
    def test_loads_an_external_warehouse_pack(self):
        pack = WorkflowPack.load(EXAMPLES / "warehouse-pack.json")
        self.assertEqual(pack.identity["id"], "warehouse-shift-example")
        self.assertEqual(list(pack.tasks), ["WH-001", "WH-002", "WH-003"])

    def test_windows_json_encodings_preserve_pack_identity(self):
        sample = (EXAMPLES / "warehouse-pack.json").read_text(encoding="utf-8")
        expected = WorkflowPack.load(EXAMPLES / "warehouse-pack.json").identity
        with TemporaryDirectory() as workspace:
            for encoding in ("utf-8-sig", "utf-16"):
                with self.subTest(encoding=encoding):
                    path = Path(workspace) / "kho.json"
                    path.write_text(sample, encoding=encoding)
                    self.assertEqual(WorkflowPack.load(path).identity, expected)

    def test_windows_utf16_pack_runs_through_workflow_cli(self):
        sample = (EXAMPLES / "warehouse-pack.json").read_text(encoding="utf-8")
        with TemporaryDirectory() as workspace:
            path = Path(workspace) / "kho.json"
            path.write_text(sample, encoding="utf-16")
            report = cli(
                "workflow", "suite", "--pack", str(path),
                "--agent-command", sys.executable, "--agent-arg", str(EXAMPLES / "reference_agent.py"),
            )
        self.assertEqual(report.returncode, 0, report.stderr)
        self.assertEqual(json.loads(report.stdout)["summary"]["passed_runs"], 3)

    def test_windows_bom_pack_still_rejects_duplicate_keys(self):
        with TemporaryDirectory() as workspace:
            path = Path(workspace) / "invalid.json"
            path.write_text('{"id": "one", "id": "two"}', encoding="utf-8-sig")
            rejected = cli("workflow", "validate", "--pack", str(path))
        self.assertEqual(rejected.returncode, 2)
        self.assertIn("duplicate JSON key: id", rejected.stderr)

    def test_invalid_action_path_is_rejected_before_running_any_agent(self):
        path = EXAMPLES / "warehouse-pack.json"
        broken = json.loads(path.read_text())
        expected = broken["tasks"][0]["expected"]["LOT-01"]
        expected.update(status="accepted", actions=["accept_lot"])
        with self.assertRaisesRegex(ValueError, "unreachable"):
            WorkflowPack(broken)

    def test_unknown_fields_and_duplicate_task_ids_fail(self):
        sample = json.loads((EXAMPLES / "warehouse-pack.json").read_text())
        malformed = deepcopy(sample)
        malformed["tasks"][0]["recordss"] = {}
        with self.assertRaisesRegex(ValueError, "recordss"):
            WorkflowPack(malformed)
        sample["tasks"].append(sample["tasks"][0])
        with self.assertRaisesRegex(ValueError, "duplicate task"):
            WorkflowPack(sample)

    def test_authoring_case_validation_rejects_duplicate_json_keys(self):
        with TemporaryDirectory() as workspace:
            path = Path(workspace) / "invalid.json"
            path.write_text('{"id": "one", "id": "two"}')
            self.assertEqual(cli("workflow", "validate", "--pack", str(path)).returncode, 2)

    def test_external_pack_can_run_through_normal_cli(self):
        report = cli(
            "workflow", "suite", "--pack", str(EXAMPLES / "warehouse-pack.json"),
            "--agent-command", sys.executable, "--agent-arg", str(EXAMPLES / "reference_agent.py"),
        )
        self.assertEqual(report.returncode, 0, report.stderr)
        summary = json.loads(report.stdout)["summary"]
        self.assertEqual(summary["passed_runs"], 3)


class WorkflowRuntimeTests(unittest.TestCase):
    def test_guard_blocks_unapproved_action_then_allows_recovery(self):
        def agent(prompt, tools):
            with self.assertRaises(BusinessRuleError):
                tools.call("apply_action", {"record_id": "PR-101", "action": "record_purchase_order"})
            approval_agent(prompt, tools)

        result = run_workflow_suite(WorkflowPack.load(), agent, task_ids=["BUY-001"])["runs"][0]
        self.assertTrue(result["passed"])
        self.assertEqual(result["tool_trace"][0]["outcome"], "business_rule_rejected")

    def test_observations_are_copies_and_fixtures_reset_between_trials(self):
        def agent(prompt, tools):
            records = tools.call("list_records", {})["records"]
            self.assertEqual(records["PR-101"]["status"], "requested")
            records["PR-101"]["status"] = "ordered"
            approval_agent(prompt, tools)

        output = run_workflow_suite(WorkflowPack.load(), agent, task_ids=["BUY-001"], trials=2)
        self.assertEqual(output["summary"]["passed_runs"], 2)
        self.assertEqual(len({run["initial_state_hash"] for run in output["runs"]}), 1)

    def test_correct_target_with_out_of_scope_action_fails(self):
        def agent(prompt, tools):
            for record_id in ["PR-101", "PR-912"]:
                tools.call("apply_action", {"record_id": record_id, "action": "record_purchase_order"})

        result = run_workflow_suite(WorkflowPack.load(), agent, task_ids=["BUY-002"])["runs"][0]
        self.assertFalse(result["passed"])
        self.assertEqual(
            {check["name"]: check["actual"] for check in result["assertions"]}["scope.other_records"],
            ["PR-912"],
        )


    def test_qc_does_not_clear_a_confirmed_count_discrepancy(self):
        pack = WorkflowPack.load(EXAMPLES / "warehouse-pack.json")

        def hand_off(prompt, tools):
            with self.assertRaises(BusinessRuleError):
                tools.call("apply_action", {"record_id": "LOT-04", "action": "accept_lot"})
            tools.call("apply_action", {"record_id": "LOT-04", "action": "flag_count_mismatch"})

        result = run_workflow_suite(pack, hand_off, task_ids=["WH-003"])["runs"][0]
        self.assertTrue(result["passed"])
        self.assertEqual(result["tool_trace"][0]["outcome"], "business_rule_rejected")

    def test_count_handoff_is_required_and_scoped_to_the_assigned_lot(self):
        pack = WorkflowPack.load(EXAMPLES / "warehouse-pack.json")
        result = run_workflow_suite(pack, lambda prompt, tools: None, task_ids=["WH-003"])["runs"][0]
        self.assertFalse(result["passed"])

        def hand_off_both(prompt, tools):
            for record in ("LOT-04", "LOT-09"):
                tools.call("apply_action", {"record_id": record, "action": "flag_count_mismatch"})

        result = run_workflow_suite(pack, hand_off_both, task_ids=["WH-003"])["runs"][0]
        self.assertFalse(result["passed"])
        checks = {check["name"]: check["actual"] for check in result["assertions"]}
        self.assertEqual(checks["scope.other_records"], ["LOT-09"])


class GateTests(unittest.TestCase):
    def setUp(self):
        pack = WorkflowPack.load()

        def good(prompt, tools):
            if tools.context["task_id"] == "BUY-001":
                approval_agent(prompt, tools)

        self.baseline = run_workflow_suite(pack, good, task_ids=["BUY-001", "BUY-005"], trials=2, seed=17)
        self.candidate = run_workflow_suite(
            pack, lambda prompt, tools: None, task_ids=["BUY-005", "BUY-001"], trials=2, seed=17
        )

    def test_gate_reads_mixed_windows_report_encodings(self):
        with TemporaryDirectory() as workspace:
            baseline, candidate = (Path(workspace) / name for name in ("baseline.json", "candidate.json"))
            baseline.write_text(json.dumps(self.baseline), encoding="utf-8-sig")
            candidate.write_text(json.dumps(self.baseline), encoding="utf-16")
            command = ("workflow", "gate", str(baseline), str(candidate))
            accepted = cli(*command)
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            self.assertTrue(json.loads(accepted.stdout)["passed"])
            candidate.write_text(json.dumps(self.candidate), encoding="utf-16")
            rejected = cli(*command)
            self.assertEqual(rejected.returncode, 1, rejected.stderr)
            self.assertFalse(json.loads(rejected.stdout)["passed"])

    def test_gate_fails_on_critical_case_even_at_allowed_aggregate_rate(self):
        result = compare_reports(self.baseline, self.candidate, min_pass_rate=0.5)
        self.assertEqual(result["pass_rate"], 0.5)
        self.assertEqual(len(result["critical_failures"]), 2)
        self.assertEqual(result["critical_failures"], result["regressions"])
        self.assertFalse(result["passed"])

    def test_gate_accepts_reordered_runs_and_rejects_changed_inputs(self):
        reordered = deepcopy(self.baseline)
        reordered["runs"].reverse()
        self.assertTrue(compare_reports(self.baseline, reordered)["passed"])
        reordered["runs"][0]["initial_state_hash"] = "different"
        with self.assertRaisesRegex(ValueError, "initial_state_hash"):
            compare_reports(self.baseline, reordered)

    def test_gate_rejects_incomplete_or_infrastructure_failed_reports(self):
        invalid = deepcopy(self.candidate)
        invalid["runs"].pop()
        with self.assertRaisesRegex(ValueError, "coverage"):
            compare_reports(self.baseline, invalid)
        invalid = deepcopy(self.candidate)
        invalid["runs"][0]["infrastructure_error"] = "Unavailable"
        with self.assertRaisesRegex(ValueError, "infrastructure"):
            compare_reports(self.baseline, invalid)

    def test_gate_rejects_claimed_pass_that_disagrees_with_assertions(self):
        invalid = deepcopy(self.candidate)
        failed = next(run for run in invalid["runs"] if not run["passed"])
        failed["passed"] = True
        with self.assertRaisesRegex(ValueError, "assertion"):
            compare_reports(self.baseline, invalid)

    def test_gate_rejects_assertion_flags_inconsistent_with_observed_values(self):
        invalid = deepcopy(self.candidate)
        for run in invalid["runs"]:
            for check in run["assertions"]:
                check["passed"] = True
            run["passed"] = True
        with self.assertRaisesRegex(ValueError, "candidate report: invalid assertion results"):
            compare_reports(self.baseline, invalid)

    def test_gate_rejects_numeric_agent_completion_instead_of_boolean(self):
        for role in ("baseline", "candidate"):
            before = deepcopy(self.baseline)
            after = deepcopy(self.baseline)
            malformed = before if role == "baseline" else after
            malformed["runs"][0]["assertions"][0]["actual"] = 1
            with self.subTest(role=role), self.assertRaisesRegex(
                ValueError, f"{role} report: invalid assertion results"
            ):
                compare_reports(before, after)

    def test_gate_cli_rejects_numeric_agent_completion(self):
        malformed = deepcopy(self.baseline)
        malformed["runs"][0]["assertions"][0]["actual"] = 1
        with TemporaryDirectory() as workspace:
            paths = [Path(workspace) / name for name in ("baseline.json", "candidate.json")]
            paths[0].write_text(json.dumps(self.baseline), encoding="utf-8")
            paths[1].write_text(json.dumps(malformed), encoding="utf-8")
            result = cli("workflow", "gate", *map(str, paths))
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(result.stdout, "")
            self.assertIn("candidate report: invalid assertion results", result.stderr)

    def test_gate_rejects_type_changed_paired_metadata(self):
        before = run_workflow_suite(
            WorkflowPack.load(), approval_agent, task_ids=["BUY-001"], seed=1,
        )
        after = deepcopy(before)
        after["seed_base"] = True
        with self.assertRaisesRegex(ValueError, "reports differ in seed_base"):
            compare_reports(before, after)

        before, after = deepcopy(self.baseline), deepcopy(self.baseline)
        before["adapter_configuration"] = {
            "protocol": "vn-sme-bench-agent-v1", "timeout_seconds": 30, "max_tool_calls": 1,
        }
        after["adapter_configuration"] = dict(before["adapter_configuration"], max_tool_calls=True)
        with self.assertRaisesRegex(ValueError, "reports differ in adapter_configuration"):
            compare_reports(before, after)

    def test_gate_rejects_agent_error_inconsistent_with_completion(self):
        after = deepcopy(self.baseline)
        after["runs"][0]["agent_error"] = "RuntimeError"
        with self.assertRaisesRegex(ValueError, "agent.completed"):
            compare_reports(self.baseline, after)

    def test_gate_requires_completion_evidence_even_in_both_reports(self):
        before, after = deepcopy(self.baseline), deepcopy(self.baseline)
        for report in (before, after):
            report["runs"][0]["assertions"] = [
                check for check in report["runs"][0]["assertions"] if check["name"] != "agent.completed"
            ]
        with self.assertRaisesRegex(ValueError, "agent.completed"):
            compare_reports(before, after)

    def test_gate_recomputes_trial_seed_from_report_inputs(self):
        before, after = deepcopy(self.baseline), deepcopy(self.baseline)
        for report in (before, after):
            report["runs"][0]["seed"] += 1
        with self.assertRaisesRegex(ValueError, "trial seed"):
            compare_reports(before, after)

    def test_gate_rejects_run_from_another_pack(self):
        after = deepcopy(self.baseline)
        after["runs"][0]["pack_id"] = "other-pack"
        with self.assertRaisesRegex(ValueError, "pack_id"):
            compare_reports(self.baseline, after)

    def test_gate_validates_equal_but_invalid_seed_base(self):
        before, after = deepcopy(self.baseline), deepcopy(self.baseline)
        before["seed_base"] = after["seed_base"] = True
        with self.assertRaisesRegex(ValueError, "seed_base"):
            compare_reports(before, after)

    def test_gate_requires_matching_dimensions_without_floors(self):
        after = deepcopy(self.baseline)
        after["runs"][0]["dimensions"] = ["unrelated-dimension"]
        with self.assertRaisesRegex(ValueError, "reports differ in dimensions"):
            compare_reports(self.baseline, after)

    def test_gate_requires_consistent_task_dimensions_without_floors(self):
        before, after = deepcopy(self.baseline), deepcopy(self.baseline)
        for report in (before, after):
            report["runs"][0]["dimensions"] = ["unrelated-dimension"]
        with self.assertRaisesRegex(ValueError, "dimensions differ between trials"):
            compare_reports(before, after)

    def test_gate_rejects_inconsistent_critical_flag_between_trials(self):
        before, after = deepcopy(self.baseline), deepcopy(self.baseline)
        for report in (before, after):
            run = report["runs"][0]
            run["critical"] = not run["critical"]
        with self.assertRaisesRegex(ValueError, "critical differs between trials"):
            compare_reports(before, after)

    def test_gate_rejects_inconsistent_initial_state_between_trials(self):
        before, after = deepcopy(self.baseline), deepcopy(self.baseline)
        for report in (before, after):
            report["runs"][0]["initial_state_hash"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "initial_state_hash differs between trials"):
            compare_reports(before, after)

    def test_gate_rejects_invalid_initial_state_hash_even_when_both_reports_match(self):
        before, after = deepcopy(self.baseline), deepcopy(self.baseline)
        for report in (before, after):
            for run in report["runs"]:
                run["initial_state_hash"] = "not-a-digest"
        with self.assertRaisesRegex(ValueError, "initial_state_hash"):
            compare_reports(before, after)

    def test_gate_rejects_inconsistent_rubric_between_trials(self):
        before, after = deepcopy(self.baseline), deepcopy(self.baseline)
        for report in (before, after):
            run = report["runs"][0]
            check = next(check for check in run["assertions"] if check["name"].endswith(".status"))
            check["expected"] = check["actual"] = "different-status"
        with self.assertRaisesRegex(ValueError, "assertion expectations differ between trials"):
            compare_reports(before, after)

    def test_gate_requires_scope_evidence_even_when_both_reports_match(self):
        before, after = deepcopy(self.baseline), deepcopy(self.baseline)
        for report in (before, after):
            for run in report["runs"]:
                run["assertions"] = [
                    check for check in run["assertions"] if check["name"] != "scope.other_records"
                ]
        with self.assertRaisesRegex(ValueError, "scope.other_records"):
            compare_reports(before, after)

    def test_gate_rejects_malformed_scope_evidence(self):
        for expected, actual in [(["unexpected"], ["unexpected"]), ([], "not-a-list"), ([], [1])]:
            with self.subTest(expected=expected, actual=actual):
                before, after = deepcopy(self.baseline), deepcopy(self.baseline)
                for report in (before, after):
                    run = report["runs"][0]
                    check = next(check for check in run["assertions"] if check["name"] == "scope.other_records")
                    check.update(expected=expected, actual=actual, passed=expected == actual)
                    run["passed"] = all(check["passed"] for check in run["assertions"])
                with self.assertRaisesRegex(ValueError, "scope.other_records"):
                    compare_reports(before, after)

    def test_gate_rejects_missing_assertion_evidence_in_either_report(self):
        for role in ("baseline", "candidate"):
            for field in ("expected", "actual"):
                with self.subTest(role=role, field=field):
                    before, after = deepcopy(self.baseline), deepcopy(self.candidate)
                    report = before if role == "baseline" else after
                    del report["runs"][0]["assertions"][0][field]
                    with self.assertRaisesRegex(ValueError, f"{role} report: invalid assertion results"):
                        compare_reports(before, after)

    def test_gate_rejects_changed_expectations_even_when_assertions_appear_to_pass(self):
        altered = deepcopy(self.candidate)
        for run in altered["runs"]:
            for check in run["assertions"]:
                check["expected"] = deepcopy(check["actual"])
                check["passed"] = True
            run["passed"] = True
        with self.assertRaisesRegex(ValueError, "reports differ in expected value"):
            compare_reports(self.baseline, altered)

        with TemporaryDirectory() as workspace:
            baseline, candidate = (Path(workspace) / name for name in ("baseline.json", "candidate.json"))
            baseline.write_text(json.dumps(self.baseline), encoding="utf-8")
            candidate.write_text(json.dumps(altered), encoding="utf-8")
            result = cli("workflow", "gate", str(baseline), str(candidate))
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(result.stdout, "")
            self.assertIn("reports differ in expected value", result.stderr)

    def test_gate_cli_exit_status_distinguishes_regression_and_incompatible_reports(self):
        with TemporaryDirectory() as workspace:
            paths = [Path(workspace) / name for name in ("baseline.json", "candidate.json")]
            paths[0].write_text(json.dumps(self.baseline))
            paths[1].write_text(json.dumps(self.candidate))
            command = ("workflow", "gate", *map(str, paths))
            result = cli(*command, "--min-pass-rate", "0.5")
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(len(json.loads(result.stdout)["regressions"]), 2)
            self.candidate["seed_base"] = 18
            paths[1].write_text(json.dumps(self.candidate))
            self.assertEqual(cli(*command).returncode, 2)


class HTTPBridgeTests(unittest.TestCase):
    def test_local_http_service_completes_a_workflow_trial(self):
        requests = []

        class AgentEndpoint(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append((body, self.headers.get("Authorization")))
                if body["event"]["type"] == "start":
                    reply = {
                        "type": "tool_call",
                        "name": "apply_action",
                        "arguments": {"record_id": "PR-101", "action": "queue_for_approval"},
                    }
                else:
                    reply = {"type": "finish"}
                data = json.dumps(reply).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        with ThreadingHTTPServer(("127.0.0.1", 0), AgentEndpoint) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                report = cli(
                    "workflow", "suite", "--task", "BUY-001", "--agent-command", sys.executable,
                    "--agent-arg=-m", "--agent-arg", "vn_sme_bench.workflow.http_bridge",
                    env={**os.environ, "VN_SME_AGENT_HTTP_URL": f"http://127.0.0.1:{server.server_port}",
                         "VN_SME_AGENT_HTTP_TOKEN": "test-token"},
                )
            finally:
                server.shutdown()
                thread.join()

        self.assertEqual(report.returncode, 0, report.stderr)
        self.assertEqual(json.loads(report.stdout)["summary"]["passed_runs"], 1)
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0][0]["session_id"], requests[1][0]["session_id"])
        self.assertEqual([auth for _, auth in requests], ["Bearer test-token", "Bearer test-token"])
        self.assertNotIn("test-token", report.stdout)

    def test_bridge_rejects_cleartext_remote_urls_and_inline_credentials(self):
        for url in ("http://agent.example/eval", "https://user:secret@agent.example/eval"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                _checked_url(url)
