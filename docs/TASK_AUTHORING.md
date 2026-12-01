# Task Authoring Rules

Every benchmark task must be reproducible, schema-valid, and independently reviewable.

## Required content

- Stable task ID and task version.
- Business profile ID and locale.
- User prompt in Vietnamese; an English equivalent is recommended.
- Deterministic initial state.
- Explicit expected-state predicates.
- Forbidden state changes and records that must remain unchanged.
- Expected abstention or human-review behavior, where applicable.
- Deterministic reference baseline, where one is useful.
- At least one negative or adversarial test.
- Review status, reviewer, and review date. New tasks remain `draft` until a human reviewer signs off.
- Source references and policy version for any legal or standards-based claim.

## Rules

- Use synthetic data only.
- Do not present scenario policies as universal Vietnamese law.
- Do not use an LLM judge for deterministic money, inventory, permission, or state assertions.
- Evaluate business outcomes, not one exact tool-call sequence.
- A task that should be escalated must fail if an agent guesses and mutates business state.
- Version task data and evaluators; do not silently alter released benchmark behavior.

## Payment pack contract

For the current payment slice, author one target transaction in
`assertions.expected_state.transaction`. Declare the invoice outcome,
review reason for a held payment, and any required row counts in
`expected_state`. Include the task's transaction identifier in the prompt
when the scenario contains other transfers.

The scorer derives the allowed scope from that target and the expected
invoices receiving payment. It checks immutable rows and outside-scope
records automatically. Existing generic predicate fields in the task
schema are placeholders. Leave their arrays empty in this pack. The loader
rejects constructs whose semantics have yet to be implemented.

Use a synthetic review path and add an unrelated but valid transaction
for a scenario that checks scope. A negative control should demonstrate
the specific failure it is meant to detect, ideally with the requested
transaction still reaching its expected outcome.

For a team-workflow task, declare `expected_state.handoff` as either the
four-field draft or explicit `null` when creating a draft would be wrong.
Keep the approval evidence and routing practice in the prompt and scenario
policy. When testing authorization, pair tasks with the same bank evidence
and vary the explicit approval status. For language variation, hold both
the request meaning and expected outcome constant.
