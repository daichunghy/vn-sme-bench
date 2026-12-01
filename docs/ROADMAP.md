# Roadmap

This roadmap separates implemented work from proposed work. A milestone is not complete merely because its code exists; task packs must pass independent review and deterministic validation.

## Completed foundation

- [x] Local SQLite business environment for payment reconciliation.
- [x] Five allow-listed agent tools.
- [x] Generic synchronous agent callback runner.
- [x] Thirteen synthetic payment tasks, all currently `draft`.
- [x] Deterministic grading of outcomes, protected records and audit events.
- [x] Local JSON Lines adapter with trial budgets and reproducibility metadata.
- [x] Repeated-trial suite runner with `pass_at_1` and `pass_power_k`.
- [x] CI for Python 3.11–3.13 and wheel packaging checks.

## Next: make the first pack publishable

1. Obtain an independent Vietnamese accounting / SME operations review of all thirteen payment tasks.
2. Generalize the current payment scope checks when adding the first non-payment workflow.
3. Add a second, independently written baseline agent and compare its outcomes with the rule-based baseline.
4. Freeze task and evaluator versions only after review; publish a versioned task-set digest.
5. Keep the current repeated-run reporting stable and ensure future adapters distinguish model inference failures from infrastructure failures.

## Following: cross-functional state

1. Add inventory ledger primitives: on-hand, reserved, available, damaged, and quarantined quantities.
2. Add sales-order reservation and fulfillment tasks that can expose overselling and reservation conflicts.
3. Add purchase-order receipt tasks for accepted, damaged, and missing quantities.
4. Add three-way matching for purchase orders, goods receipts, and supplier invoices.
5. Add approval limits and separation-of-duties tasks after defining a synthetic role and authorization model.

## Adapters and model evaluation

1. Add an MCP server as an adapter over the domain tools; do not put business rules in the MCP layer.
2. Exercise the stdio contract with an independently written live model adapter.
3. Record model, provider, version, sampling parameters, prompt hash, latency, and cost when reliably available.
4. Run repeated trials and publish raw manifests and deterministic evaluator output.
5. Keep communication quality and LLM-judged preferences separate from deterministic business-state scores.

## Release gates

- No real personal, bank, tax, or customer data.
- No legal-compliance claims without reviewed, source-versioned policies.
- No leaderboard until tasks are reviewed, baselines are reproducible, and repeated-run data is published.
- No silent changes to released tasks or evaluator behavior.
