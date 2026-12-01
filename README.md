# VN-SME-Bench

A deterministic benchmark foundation for AI agents performing Vietnamese SME operating workflows.

## Current build 0.3.1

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

- One local synthetic business profile with company-specific work practices and VND.
- Payment and invoice primitives only. Inventory, purchasing, approvals, role permissions, and multi-entity workflows are not implemented yet.
- The counterparty field is a synthetic normalized customer reference, not a verified bank identity. Real integrations must not fabricate this value.
- No tax calculations, statutory accounting claims, official e-invoice integration, real bank connectivity, or legal-compliance claim.
- The runner currently ships with a payment pack, a local stdio adapter and a Python callback. Live models, MCP and independently reviewed tasks remain future work.

Read the [research and design justification](docs/VALIDATION_DESIGN.md). See also [`docs/PRODUCT_SPEC.md`](docs/PRODUCT_SPEC.md), [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/RESEARCH.md`](docs/RESEARCH.md), and [`docs/ROADMAP.md`](docs/ROADMAP.md) for scope and next milestones. Release notes are in [`CHANGELOG.md`](CHANGELOG.md).

## Contributing and security

See [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`SECURITY.md`](SECURITY.md). CI tests Python 3.11, 3.12, and 3.13.

## License

Apache-2.0. See [`LICENSE`](LICENSE).
