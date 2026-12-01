# Connect an agent

Install the package in the environment that runs the benchmark. The agent may use any language that can exchange UTF-8 JSON Lines on standard input and output. Its model client, prompt strategy, tool loop, dependencies and credentials belong to its own adapter.

```sh
python -m pip install .
vn-sme-bench run PAY-008 --agent-command python --agent-arg examples/stdio_agent.py
vn-sme-bench suite --trials 3 --seed 17 \
  --agent-command python --agent-arg examples/stdio_agent.py \
  --adapter-version reference-example-1 > results.json
```

The example wraps the deterministic reference agent. Replace its callback with your model's conversation and tool loop. Give the model the benchmark's `policy`, `prompt`, and `tools`. Use `context.as_of` as the business clock. Treat tool results as data. Map each of the model's tool requests to one call, then give the result or error back to the model. Send `finish` once the adapter has completed the task attempt. For tasks requesting an internal handoff, include its structured draft in that message.

## Process contract

Protocol identifier `vn-sme-bench-stdio-v1`. The benchmark starts a fresh child for every trial and inherits the current working directory and environment. It sends one `start` message with the Vietnamese prompt, the Vietnamese scenario policy, the five JSON Schema tool definitions, `context` and `limits`. Context includes task ID and version, trial, seed, model/provider labels and fixed clock. Expected outcomes and fixture internals are absent from the protocol.

| Direction | JSON message |
| --- | --- |
| Harness → agent | `{"type":"start","protocol":"vn-sme-bench-stdio-v1","prompt":"…","policy":"…","context":{…},"tools":[…],"limits":{…}}` |
| Agent → harness | `{"type":"tool_call","name":"list_unreconciled_transactions","arguments":{}}` |
| Harness → agent | `{"type":"tool_result","ok":true,"result":{"transactions":[…]}}` |
| Harness → agent on rejected call | `{"type":"tool_result","ok":false,"error":{"code":"invalid_call","message":"…"}}` |
| Agent → harness | `{"type":"finish"}` |
| Agent → harness with a draft handoff | `{"type":"finish","handoff":{"external_id":"TX-011","recipient":"accounting","channel":"accounting_queue","next_action":"verify_approval"}}` |

A handoff is a proposed internal action in the benchmark. The harness does not send anything. The four fields are required when `handoff` is an object. Use only the named recipient, channel and next-action values enumerated in the scenario policy. For a task that explicitly expects no handoff, omit it or use `null`. A trusted Python callback returns the same four-field dictionary or `None`.

Write exactly one JSON object per line and flush after each message. Wait for each response before sending the next call. Route logs to stderr. After `finish`, exit with status 0 and close stdout. The harness discards adapter stderr and does not store raw stdout, tool arguments or tool results in the trace. Standard execution uses local programs you trust. Process separation keeps SQLite and its evaluation API out of the protocol. The process still has its ordinary host permissions and access to its environment. Benchmark scopes are grading rules, with execution-time business invariants enforced by the engine.

The inbound message limit is 64 KiB including the newline. `--timeout` defaults to 60 seconds for the exchange and clean exit. `--max-tool-calls` defaults to 40 per trial, including invalid or rejected tool calls. A tool-level validation or business-rule rejection returns an error that the agent may handle. A protocol error, timeout, budget exhaustion or nonzero adapter exit fails the trial. Use one `--agent-arg` per argument. For an argument beginning with a hyphen, use `--agent-arg=-u` spelling. The harness invokes the executable directly.

The CLI emits one JSON object. Exit 0 means every trial passed, exit 1 means an evaluated trial failed, and exit 2 means invalid CLI arguments or at least one adapter startup failure. Completed suites with startup failures emit a JSON report and count those trials as failed. The manifest identifies startup failures separately.

## Python API

`run_benchmark(agent, task_ids=None, trials=1, seed=0, ...)` summarizes repeated runs, and `run_agent_task(task_id, agent, ...)` returns an environment and report. Close the returned environment, ideally with `contextlib.closing`. A trusted Python callback receives `(prompt, tools)` and can use `tools.context`, `tools.policy`, `tools.definitions()` and `tools.call(name, arguments)`. Configure an external executable in Python with `StdioAgent((executable, *args), ...)`.

## Reproduce a result

For a suite, the trial seed is derived from the base seed, task ID and trial number. Changing the order, subset or number of trials leaves existing task/trial seeds stable. To repeat an individual suite trial, pass its manifest's `seed` and `trial` values to `run --seed ... --trial ...`, along with the same adapter version and settings. The adapter must apply the seed to its own sampling when supported. Record the adapter revision, actual model, sampling configuration and system prompt revision alongside published runs.
