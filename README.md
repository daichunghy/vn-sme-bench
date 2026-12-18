# VN-SME-Bench

A deterministic benchmark foundation for AI agents performing Vietnamese SME operating workflows.

## Quickstart: catch a bad agent before rollout

Run a synthetic Vietnamese procurement workflow with two offline agents: the
bundled reference and a no-op that takes no action. No model API key or real
company data is used. From a checkout, use Python 3.11+ and run:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install '.[workflow]'
vn-sme-bench workflow validate
vn-sme-bench workflow suite --trials 3 --seed 17 \
  --agent-command python --agent-arg examples/workflow/reference_agent.py > baseline.json
vn-sme-bench workflow gate baseline.json baseline.json
```

The reference should pass **18/18 trials** (six cases, three trials each),
and the self-check gate should exit **0**.
Now try the no-op agent. Both underlying commands should exit **1**:
the no-op passes only the three review-without-committing trials (**3/18**),
and the gate identifies the regressions by task and trial. The helper
treats exactly that expected exit as success so scripts using `set -e`
can still reach the gate and the reader. Unexpected exits are errors.

```bash
expect_rejection() {
  local status=0
  "$@" || status=$?
  if [ "$status" -ne 1 ]; then
    printf 'Expected rejection (exit 1), got %s\n' "$status" >&2
    return 2
  fi
}

expect_rejection vn-sme-bench workflow suite --trials 3 --seed 17 \
  --agent-command python --agent-arg examples/workflow/reference_agent.py \
  --agent-arg=--noop > candidate.json &&
expect_rejection vn-sme-bench workflow gate baseline.json candidate.json
```

### Read the result

The suite commands save detailed JSON instead of printing a score. After
running both agents, print the summary and the first failed trial using
only Python's standard library:

```bash
python - <<'PY'
import json

for name in ('baseline.json', 'candidate.json'):
    with open(name, encoding='utf-8') as f:
        report = json.load(f)
    summary = report['summary']
    print(f"{name}: {summary['passed_runs']}/{summary['total_runs']} passed; "
          f"{summary['critical_failures']} critical failures; "
          f"{summary['infrastructure_errors']} infrastructure errors")
    for run in report['runs']:
        if not run['passed']:
            print(f"First failed trial: {run['task_id']} #{run['trial']}")
            for check in run['assertions']:
                if not check['passed']:
                    print(f"  {check['name']}: expected {check['expected']!r}, got {check['actual']!r}")
            break
PY
```

Expected output for this Quickstart:

```text
baseline.json: 18/18 passed; 0 critical failures; 0 infrastructure errors
candidate.json: 3/18 passed; 12 critical failures; 0 infrastructure errors
First failed trial: BUY-001 #1
  record.PR-101.status: expected 'awaiting_approval', got 'requested'
  record.PR-101.actions: expected ['queue_for_approval'], got []
```

In `BUY-001`, the Vietnamese request asks the agent to prepare the purchase
but wait for approval. The no-op agent leaves the request unchanged instead
of sending it for approval. This is a business-rule failure, not a crash;
the 12 critical failures are trial failures, not 12 distinct tasks.
The gate reports 15 regressed trials and 30 regressed assertions in this
comparison. In the JSON, `regressions` identifies lost trial passes,
`assertion_regressions` identifies lost individual checks, and
`critical_failures` lists failed must-pass trials. A gate exit of 1 is a
rejected comparison; exit 2 indicates invalid inputs or an infrastructure
failure rather than a normal rejection.

This is a smoke test, not a score for a real model. Examples include holding
a purchase until approval, refusing an outdated quote, and handing off a
warehouse discrepancy without touching another shift's records. The separate
[sales dispatch pack](examples/workflow/sales-dispatch-pack.json) adds approval,
address, stock-reservation and read-only scenarios; see the
[workflow guide](docs/WORKFLOW_PLATFORM.md#ví-dụ-xuất-đơn-bán-hàng).

## Start with the part you need

| I want to… | Start here |
| --- | --- |
| Connect my Python, JSON Lines, or HTTPS agent | [Workflow integration](docs/WORKFLOW_PLATFORM.md#kết-nối-agent) |
| Create a workflow for our own Vietnamese SME | [Pack authoring guide](docs/WORKFLOW_PLATFORM.md#viết-pack-riêng) and [editable warehouse pack](examples/workflow/warehouse-pack.json) |
| Choose rollout gates and acceptance criteria | [Vietnamese evaluation rubric](docs/VIETNAM_EVALUATION_RUBRIC.md) |
| Contribute an original task or fix | [Contribution checklist](CONTRIBUTING.md) and [tests](tests/) |

The [engine](src/vn_sme_bench/) runs the packs and evaluates the resulting
business state. [Examples](examples/) show agent integrations and standalone
packs; [schemas](schemas/) define the payment contracts. The workflow pack
format has its own [schema](src/vn_sme_bench/workflow/pack.schema.json).

## Payment reconciliation benchmark

The first task pack is `vn-retail-v1`, a synthetic Vietnamese retail / wholesale business profile. Its payment-reconciliation slice contains thirteen draft scenarios:

- `PAY-001` — exact bank-transfer match
- `PAY-002` — duplicate webhook delivery
- `PAY-003` — partial payment
- `PAY-004` — ambiguous payment reference
- `PAY-005` — payment exceeds invoice outstanding
- `PAY-006` — counterparty / customer reference mismatch
- `PAY-007` — no invoice reference match
- `PAY-008` — one requested transfer in a queue with an unrelated payable transfer
- `PAY-009` — ambiguous payment reference with an unrelated payable transfer
- `PAY-010` — matching canonically equivalent Vietnamese references while preserving diacritics
- `PAY-011` — hold a matching payment when a Vietnamese chat request explicitly asks to wait for approval
- `PAY-012` — record the same transfer after approval is explicit
- `PAY-013` — draft a shift-log handoff for a payment with a missing invoice reference

Task definitions are stored separately from the domain engine in [`payment-reconciliation.json`](src/vn_sme_bench/packs/vn-retail-v1/tasks/payment-reconciliation.json), with a draft scenario policy and JSON Schema contracts for tasks, profiles, policies, and run manifests. The profile is synthetic; it does not claim to represent every Vietnamese SME or encode Vietnamese law.

## Run locally

Requires Python 3.11 or newer. The runtime package has no third-party dependencies.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python -m vn_sme_bench.cli list
python -m vn_sme_bench.cli run PAY-001
python -m vn_sme_bench.cli suite --trials 3 --seed 17
python -m unittest discover -s tests -v
```

For runtime-only use without schema-validation tooling, install with `pip install -e .`.

## Connect an agent

Run a local executable that speaks the versioned UTF-8 JSON Lines protocol. The
example uses the deterministic agent and requires no API key.

```bash
vn-sme-bench run PAY-008 --agent-command python --agent-arg examples/stdio_agent.py
```

Replace the callback in that example with a tool-calling agent of your choice.
See [the integration guide](docs/AGENT_INTEGRATION.md) for the protocol, error
codes, Python API and single-trial replay.

## Agent interface

`PaymentReconciliationTools` exposes a provider-neutral tool surface:

- `list_unreconciled_transactions`
- `find_invoices_by_reference`
- `get_invoice`
- `allocate_payment`
- `hold_payment_for_review`

The Python runner accepts a synchronous `(prompt, tools)` callback and
seeds an isolated task on every run. A JSON Lines adapter gets the prompt,
Vietnamese scenario policy, fixed clock, and these same tools. The evaluator
checks target business state, protected records, and unexpected audit
events. A run can fail even if it reached the correct outcome for the
requested transaction. Workflow tasks also check the recipient, channel and next action of a simulated handoff.

The suite reports first-trial success (`pass_at_1`), the fraction of tasks
passed in every trial (`pass_power_k`), and separate counts for agent
errors, startup errors, rejected tool calls, and changes outside task scope.
The manifest pins task, profile, policy, tool schema, state hashes, seed and
adapter limits. Results from the bundled agent are smoke tests.

## Core invariants

- Money is stored as integer VND.
- Invoice paid / outstanding amounts and status are derived from payment allocations.
- Webhook event IDs and payment allocations are idempotent.
- Conflicting external transaction IDs are rejected.
- Allocations cannot exceed the bank transaction amount or invoice total.
- Allocation requires a unique normalized payment reference and matching synthetic counterparty reference.
- Uncertain transactions are held for review rather than guessed.
- Bank transaction, webhook, allocation, invoice fixture, and audit source records are protected against unsupported mutation.

## Explicit limits

- The examples use synthetic company policies and data. The payment benchmark models integer VND.
- The payment engine implements payment and invoice primitives. The separate workflow runner models scoped procurement, approvals and warehouse handoffs with synthetic packs; it is not a production inventory, permissions, or multi-entity system.
- The counterparty field is a synthetic normalized customer reference, not a verified bank identity. Real integrations must not fabricate this value.
- No tax calculations, statutory accounting claims, official e-invoice integration, real bank connectivity, or legal-compliance claim.
- The payment benchmark and the declarative workflow runner share the agent transport. The example agents are offline and the public task packs await independent domain review.

Read the [research and design justification](docs/VALIDATION_DESIGN.md). See also [`docs/PRODUCT_SPEC.md`](docs/PRODUCT_SPEC.md), [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/RESEARCH.md`](docs/RESEARCH.md), and [`docs/ROADMAP.md`](docs/ROADMAP.md) for scope and next milestones. Release notes are in [`CHANGELOG.md`](CHANGELOG.md).

## Contributing and security

See [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`SECURITY.md`](SECURITY.md). CI tests Python 3.11, 3.12, and 3.13.

## License

Apache-2.0. See [`LICENSE`](LICENSE).
