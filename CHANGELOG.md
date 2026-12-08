# Changelog

## Unreleased

- Reject paired assertion regressions even when a trial was already failing in
  the baseline; gate output includes the task, trial, and assertion name.

- Extend the synthetic warehouse example pack to 1.1.0: hand off a confirmed
  count mismatch for recount even when QC approved its physical condition.
  Put-away requires both QC clearance and a matching count; unrelated lots must
  stay untouched. Regenerate both sides of a gate with the same pack version.

All notable project changes are recorded here.

## [0.4.0] - 2026-12-01

- Load external workflow packs through a JSON Schema and semantic fixture validator.
- Ship a procurement suite and an external warehouse example with state and audit checks.
- Connect an agent HTTP endpoint through the shared stdio transport.
- Gate CI on comparable task-level trials, critical failures, and minimum pass rate.

## [0.3.1] - 2026-12-01

- Add paired approval scenarios with identical financial evidence and different posting authority.
- Add a simulated shift handoff and grade its recipient, channel, and next action.
- Add an optional structured handoff result to the Python and stdio agent contracts.
- Document which cultural and workflow signals are exercised and which require human assessment.

## [0.3.0] - 2026-12-01

- Run trusted external adapters through a versioned JSON Lines protocol. The CLI records configurable timeout and call limits, distinguishes startup failures, and ships with an offline example.
- Grade protected records and unexpected audit events alongside the requested business outcome. Add red controls for collateral mutations and incorrect transient actions.
- Add three synthetic scenarios covering scoped reconciliation, scoped escalation, and Vietnamese Unicode reference matching.
- Publish the Vietnamese scenario policy to adapters. Record structured tool outcomes and agent duration without raw tool arguments or results.
- Derive stable per-task seeds across suite filters and expose CLI replay via manifest seed and trial.
- The task pack, policy, fixture clock and evaluator changed. Compare results using matching manifest versions and digests.

## [0.2.0] - 2026-12-01

### Added

- Provider-neutral payment-reconciliation tool facade with five allow-listed business tools.
- Generic synchronous agent runner and deterministic reference agent using the same tool surface.
- Versioned `vn-retail-v1` task pack with seven payment-reconciliation scenarios.
- JSON Schemas for task definitions, business profiles, policies, and run manifests.
- Reproducibility manifests with task-set, profile, policy, tool-schema, initial-state, and final-state digests.
- GitHub issue and pull-request templates for bugs and benchmark task proposals.

### Changed

- Allocation now requires a unique normalized payment reference and a matching synthetic counterparty reference.
- Monetary inputs reject floats, booleans, and numeric strings rather than silently truncating or coercing them.
- Invoice fixtures, bank transaction identity fields, webhook events, allocations, and audit events are protected against unsupported mutation.
- Task definitions are loaded from the versioned JSON pack rather than embedded in Python source.

### Validation

- 42 unit and schema tests pass locally.
- Reference baseline passes all seven tasks; a no-op agent fails all seven.
- The wheel builds and includes the profile and task-pack JSON resources.
- The built wheel installs in an isolated target and runs the task pack without runtime dependencies.

### Limitations

- All seven tasks remain draft pending independent human review.
- No MCP server, live model adapter, inventory, purchasing, approvals, or production integrations are included.
- The counterparty field is synthetic benchmark data, not a verified bank identity.
