# Product Specification — Foundation Build 0.3.1

## Product

VN-SME-Bench is an open benchmark and local simulation environment for evaluating whether AI agents can perform Vietnamese SME operating workflows correctly, safely, and consistently.

## Initial profile

`vn-retail-synthetic-001` represents a synthetic Vietnamese retail / wholesale trading SME. It uses Vietnamese task prompts, VND, synthetic customer and invoice records, and a fixed `Asia/Ho_Chi_Minh` task clock. The profile is a controlled benchmark fixture, not a claim about all Vietnamese SMEs.

## Implemented vertical slice: payment reconciliation

Thirteen tasks are shipped in the `vn-retail-v1` pack:

1. Exact bank-transfer match.
2. Duplicate webhook delivery.
3. Partial payment.
4. Ambiguous payment reference.
5. Payment exceeding invoice outstanding.
6. Counterparty / customer reference mismatch.
7. No invoice reference match.
8. One requested transfer in a shared queue.
9. An ambiguous transfer with an unrelated payment in the same queue.
10. Canonically equivalent Vietnamese references with a distinct unaccented candidate.
11. Matching transfer held when explicit approval is pending.
12. Matching transfer posted once explicit approval is present.
13. Missing-reference transfer handed off to the next shift through the shift log.

Task data is versioned separately from the engine and validated against `schemas/task.schema.json`. Each task carries its own initial state, prompt, expected state, pack profile, review status, and policy version.

## Agent interface

Workflow tasks additionally grade a proposed internal handoff and require the expected recipient, channel and next action. The provider-neutral tool facade exposes read operations (`list_unreconciled_transactions`, `find_invoices_by_reference`, `get_invoice`) and controlled writes (`allocate_payment`, `hold_payment_for_review`). The runner accepts a synchronous agent callback, initializes an isolated task, captures tool-call count and agent errors, and evaluates the outcome, protected state, and new audit events. The CLI can run local executables using a versioned UTF-8 JSON Lines contract. The suite runner supports repeated trials and reports `pass_at_1` and `pass_power_k` separately. MCP and provider-specific function-calling adapters are intentionally separate from the core.

## Core invariants

1. External bank transaction IDs are unique and immutable.
2. Webhook event IDs are idempotent; conflicting payload reuse is rejected.
3. Payment allocation idempotency keys cannot be reused with different data.
4. Allocations cannot exceed the bank transaction amount or invoice total.
5. An allocation must target the unique invoice matching the normalized reference.
6. The synthetic counterparty reference must match the invoice customer reference.
7. Invoice paid amount, outstanding amount, and status are derived from allocations.
8. Ambiguous, missing, mismatched, and overpaid transactions are held for review.
9. Audit events, webhook events, payment allocations, and source fixture records are append-only / immutable within this slice.
10. The evaluator grades business-state predicates and observes side effects. Read-only tool sequences can vary.

## Not included yet

MCP server, live model adapters, inventory, purchasing, approval workflows, tax, statutory accounting, real bank feeds, official e-invoice integrations, and production multi-user authorization are not included in 0.3.1.
