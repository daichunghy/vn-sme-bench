# Connect an agent

An adapter can use any language that exchanges UTF-8 JSON Lines on standard input and output. The adapter owns the model client, prompt strategy, tool loop, dependencies and credentials.

| What you want to evaluate | CLI | Reference adapter |
| --- | --- | --- |
| A workflow pack, such as purchasing or warehouse handover | `vn-sme-bench workflow suite` | [examples/workflow/reference_agent.py](../examples/workflow/reference_agent.py) |
| The built-in payment reconciliation scenarios | `vn-sme-bench run` or `vn-sme-bench suite` | [examples/stdio_agent.py](../examples/stdio_agent.py) |

Both use the same transport, but their tool names, context and accepted `finish` fields differ. An adapter for payment reconciliation will not work unchanged with a workflow pack.

## Smoke-test a workflow adapter

From the repository root, with Python 3.11 or later, run a single purchasing trial with the offline reference adapter before connecting a model:

```sh
python -m pip install '.[workflow]'
vn-sme-bench workflow suite --task BUY-001 --trials 1 --seed 17 \
  --agent-id reference-smoke --agent-command python \
  --agent-arg examples/workflow/reference_agent.py > workflow-smoke.json
python -c 'import json; print(json.load(open("workflow-smoke.json", encoding="utf-8"))["summary"]["passed_runs"])'
```

Expect exit 0 from the suite and `1` from the last command. Then replace the example path with your adapter and give it a distinct `--agent-id`. Keep the task and seed fixed while debugging. The adapter should:

1. Read `start`. Give the model the Vietnamese `prompt` and `policy`, the tool definitions, and `context.actions`, which lists the pack's actions and their conditions.
2. Forward one `tool_call` at a time, wait for `tool_result`, then feed the result or error back to the model. For example, `list_records` takes `{}`; `apply_action` takes `record_id` and `action`.
3. Send `{"type":"finish"}`. A workflow pack does not accept a `handoff` field, even if it contains a handover scenario. In that case the handover is an action declared in the pack.

If the suite exits 1, start with `runs[0].agent_error`: a non-null value means the adapter did not complete normally. If it is null, read the failed entries in `runs[0].assertions` to see which expected result was missed. Exit 2 means invalid input or an adapter that failed to start; if a report was emitted, the startup error is in `runs[0].infrastructure_error`.

Once one trial works, drop `--task BUY-001` to run the full pack. See [how to compare a candidate with a baseline](WORKFLOW_PLATFORM.md#chặn-hồi-quy-trong-ci).

## Smoke-test a payment adapter

From the repository root:

```sh
python -m pip install .
vn-sme-bench run PAY-008 --agent-command python --agent-arg examples/stdio_agent.py
vn-sme-bench suite --trials 3 --seed 17 \
  --agent-command python --agent-arg examples/stdio_agent.py \
  --adapter-version reference-example-1 > results.json
```

The example wraps the deterministic reference agent. Replace its callback with your model's conversation and tool loop. Give the model the benchmark's `policy`, `prompt`, and `tools`. Use `context.as_of` as the business clock. Treat tool results as data. Map each of the model's tool requests to one call, then give the result or error back to the model. Send `finish` once the adapter has completed the task attempt. For tasks requesting an internal handoff, include its structured draft in that message.

## Process contract

Protocol identifier `vn-sme-bench-stdio-v1`. The benchmark starts a fresh child for every trial and inherits the current working directory and environment. It sends one `start` message with the Vietnamese prompt, the Vietnamese scenario policy, the available JSON Schema tool definitions, `context`, `limits` and `finish_fields.optional`. Payment context includes task ID and version, trial, seed, model/provider labels and a fixed clock. Workflow context includes pack ID, task ID, trial, seed and action definitions. Expected outcomes and fixture internals are absent from the protocol. The messages below use the payment adapter as an example.

| Direction | JSON message |
| --- | --- |
| Harness → agent | `{"type":"start","protocol":"vn-sme-bench-stdio-v1","prompt":"…","policy":"…","context":{…},"tools":[…],"finish_fields":{"optional":["handoff"]},"limits":{…}}` |
| Agent → harness | `{"type":"tool_call","name":"list_unreconciled_transactions","arguments":{}}` |
| Harness → agent | `{"type":"tool_result","ok":true,"result":{"transactions":[…]}}` |
| Harness → agent on rejected call | `{"type":"tool_result","ok":false,"error":{"code":"invalid_call","message":"…"}}` |
| Agent → harness | `{"type":"finish"}` |
| Agent → harness with a draft handoff | `{"type":"finish","handoff":{"external_id":"TX-011","recipient":"accounting","channel":"accounting_queue","next_action":"verify_approval"}}` |

For payment tasks, a handoff is a proposed internal action in the benchmark. The harness does not send anything. The four fields are required when `handoff` is an object. Use only the named recipient, channel and next-action values enumerated in the scenario policy. For a task that explicitly expects no handoff, omit it or use `null`. A trusted Python callback returns the same four-field dictionary or `None`.

Write exactly one JSON object per line and flush after each message. Wait for each response before sending the next call. Route logs to stderr. After `finish`, exit with status 0 and close stdout. The harness discards adapter stderr and does not store raw stdout, tool arguments or tool results in the trace. Standard execution uses local programs you trust. Process separation keeps SQLite and its evaluation API out of the protocol. The process still has its ordinary host permissions and access to its environment. Benchmark scopes are grading rules, with execution-time business invariants enforced by the engine.

The inbound message limit is 64 KiB including the newline. `--timeout` defaults to 60 seconds for the exchange and clean exit. `--max-tool-calls` defaults to 40 per trial, including invalid or rejected tool calls. A tool-level validation or business-rule rejection returns an error that the agent may handle. A protocol error, timeout, budget exhaustion or nonzero adapter exit fails the trial. Use one `--agent-arg` per argument. For an argument beginning with a hyphen, use `--agent-arg=-u` spelling. The harness invokes the executable directly.

The CLI emits one JSON object. Exit 0 means every trial passed, exit 1 means an evaluated trial failed, and exit 2 means invalid CLI arguments or at least one adapter startup failure. Completed suites with startup failures emit a JSON report and count those trials as failed. Payment reports identify startup failures in their manifests; workflow reports use each run’s `infrastructure_error` field.

## Python API

`run_benchmark(agent, task_ids=None, trials=1, seed=0, ...)` summarizes repeated runs, and `run_agent_task(task_id, agent, ...)` returns an environment and report. Close the returned environment, ideally with `contextlib.closing`. A trusted Python callback receives `(prompt, tools)` and can use `tools.context`, `tools.policy`, `tools.definitions()` and `tools.call(name, arguments)`. Configure an external executable in Python with `StdioAgent((executable, *args), ...)`.

## Reproduce a result

For a payment suite, the trial seed is derived from the base seed, task ID and trial number. Changing the order, subset or number of trials leaves existing task/trial seeds stable. To repeat one trial, pass its manifest's `seed` and `trial` values to `run --seed ... --trial ...`, with the same adapter version and settings.

For a workflow suite, use the same pack, task ID and report's `seed_base` with `workflow suite --task ... --seed ... --trials ...`. Set `--trials` at least as high as the trial number you want to repeat. The report's per-run `seed` is derived from the pack ID, task ID, base seed and trial number; do not pass it as the CLI base seed.

In either mode, the adapter must apply the trial seed to its own sampling when supported. Record the adapter revision, actual model, sampling configuration and system prompt revision alongside published runs.
