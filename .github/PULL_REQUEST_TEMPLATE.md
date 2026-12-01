## Summary

<!-- What changed and which task / issue does it affect? -->

## Task and policy impact

- [ ] No task behavior changed.
- [ ] Task data or evaluator changed; task version and release notes updated.
- [ ] Any legal / standards-based claim has an official source, clause, scope, and effective date.
- [ ] Synthetic-only data is used.

## Validation

- [ ] `python -m compileall -q src tests`
- [ ] `python -m unittest discover -s tests -v`
- [ ] Task and profile JSON Schemas validate.
- [ ] Reference agent passes affected tasks.
- [ ] No-op agent fails tasks that require an action.
- [ ] Unrelated state and harmful side effects are checked.

## Reviewer notes

<!-- Explain any assumptions, limitations, or migration requirements. -->
