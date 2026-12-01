# Architecture

## Current vertical slice

1. `environment.py` owns SQLite state, domain invariants, and business operations.
2. `packs/vn-retail-v1/` stores the synthetic business profile and versioned task definitions.
3. `tools.py` exposes a provider-neutral, allow-listed tool surface.
4. `reference_agent.py` implements a deterministic baseline using only that tool surface.
5. `reference.py` initializes isolated tasks and runs any synchronous `PaymentAgent` callback.
6. `evaluator.py` grades the requested outcome, protected records, unexpected audit events, and the structured handoff in applicable tasks.
7. `benchmark.py` runs selected tasks across repeated trials and aggregates `pass_at_1` and `pass_power_k`.
8. Run manifests pin the task pack, profile, policy, tool schema, initial state, and final state with SHA-256 digests.
9. `stdio.py` implements the local JSON Lines protocol. `cli.py` runs a task or suite with the bundled agent or an external adapter.

## Agent-facing tools

- `list_unreconciled_transactions`
- `find_invoices_by_reference`
- `get_invoice`
- `allocate_payment`
- `hold_payment_for_review`

`PaymentReconciliationTools.call(name, arguments)` is the dispatch boundary. Unknown tool names are rejected. Adapters should translate the tool definitions rather than expose SQLite or pass arbitrary SQL to an agent.

## Invariants enforced today

- Money is integer VND.
- Invoice paid amount, outstanding amount, and status are derived from allocations.
- Webhook event IDs and allocation idempotency keys are checked.
- External transaction IDs cannot be reused with conflicting immutable fields.
- Allocations cannot exceed the bank transaction amount or invoice total.
- An allocation must target the unique invoice matching the reference after whitespace, case and Unicode normalization and synthetic counterparty reference.
- Payment allocations, audit events, webhook events, bank transaction identity fields, and invoice source records are protected from unsupported mutation.
- Ambiguous, missing, mismatched, and overpaid transactions are held for review.

## Explicit limitations

- The counterparty field is a normalized synthetic customer reference. Real bank feeds may not provide a verified customer identity; integrations must not invent one.
- The engine is a single-process benchmark foundation, not a production accounting system.
- It does not yet model authorization roles, approvals, inventory, procurement, tax, statutory accounting, or legal compliance.
- The tool facade is the integration boundary. The stdio protocol runs trusted local adapters. MCP and live provider examples are outside this release.

## Intended future boundary

Agent adapters call domain operations through `PaymentReconciliationTools`. They do not receive unrestricted SQL or mutate database tables directly. MCP is an adapter, not the domain model or authorization source.

## Declarative workflow packs

The workflow runner owns versioned JSON packs, isolated in-memory state,
evaluation by task, and the paired report gate. Its tool facade shares the
existing JSON Lines transport with the payment benchmark. Python adapters
can invoke the same runner directly. The HTTPS bridge translates each
stdio event into a turn request to an existing service. See
[workflow pack authoring and CI](WORKFLOW_PLATFORM.md).
