# Report 013 — Category C: exploration
Status: done — six recordings made and examined. No replay, no key. `verify` fails on every T2 pair, as left.
Tables: `tasks/013-category-c-exploration.tables.md`.

## Done
- Part A: `[category]` takes `fixture` and `claude_args`; a scenario across categories with different values is an error; flags that `run_case` sets are refused in `claude_args`. `run_case` makes the fixture before step 1, stores `scratch/00.json` and `scratch/NN.json` (path, size), stops a step after `--step-timeout` (default 300 s) together with what it started and calls the run invalid. Manifest: `claude_args`, `fixture`, `fixture_file`, `fixture_sha256`, `step_timeout_seconds`.
- Part B: `C1`, `C2`, `C3`, `C4`, `C5` and `C1-C5` recorded with `--auth subscription --model dev`, profile `clean`; `extract`, `verify`, `inventory` on each. 6 recordings of 8 allowed, no repeat.

## Verified
- Tests: 330 pass offline (289 before). `run_case --list` shows categories A and C. The category A recordings still pass `verify`.
- Every step of every recording ended by itself (exit code 0), far inside the limit; `inventory` reports no problem for any of the six: auth subscription, model `claude-haiku-5-5` in all 23 `main` requests and responses.
- `verify`: P1, P2.<step>, T1, T2.0 and T3.<step> PASS in all six. **Every T2 pair row FAILs**: C1, C2, C3, C5 one each (T2.1); C4 four (T2.1–T2.4); C1-C5 nine (T2.1–T2.9). 17 FAIL rows of 55.
- `extract` placed every record in a step and in the one `main` chain. No known-type list needed a name.
- Secret check on the staged diff, this report and the tables file: no match; nothing from `logs/` staged; no tool output, no file name beyond the fixture's and `test/hello.txt`. HOWTO updated.

## Why T2 fails (structure; per-path tables in the tables file)
- Inside a step the request after a tool call is a **thread continuation** (F-067): `thread.type` `continue` with `thread.previous_message_id`; `messages` only a `user` message of `tool_result` blocks and one system-role message; `system` cut to the billing line; no `tools`; one `data_flow.edges` entry per tool result. T2 expects the whole previous conversation and reports 7–44 differences. R3, R4 and R5 apply and hold in every pair.
- At a step boundary the next request is whole again (`create`), and T2 compares it with a short `continue` request.

## Deviations
- None. The scratch directory of a run stays under `/tmp/claude-replay-scratch` when it is not empty (17 MB per category C run), as before.

## Findings
F-067 thread continuation inside a step · F-068 the next step's request equals what the thread requests add up to · F-069 the loop: requests, stop reasons, blocks, tools · F-070 how a tool result travels · F-071 `verify` on category C · F-072 CLI output of a step with tools · F-073 outcome, usage and cost

## Open questions
1. Proposed rule for a `continue` request ("R6"): `thread.previous_message_id` is the id of the previous response; `messages` is one `user` message whose `tool_result` blocks carry the `tool_use` ids of that response, in order, followed by system-role messages only; `system` is the billing line alone (R3); `tools` absent; `data_flow.edges` one per tool result with those ids; every other key equal to the step's `create` request.
2. Proposed rule for a `create` request after a tool loop ("R7"): its `messages` must start with the conversation rebuilt from the log — the last `create` request's messages, then per `continue` request the assembled previous answer and its two messages, then the assembled last answer — and `system`, `tools` and the other keys are compared with the previous `create` request, not the previous record. Checked offline on the scenario: holds at all four boundaries (F-068).
3. **Replay.** A `continue` request does not contain the conversation; it names a message the server must still hold. Is such a record replayed as recorded (and a rejection is the finding), rebuilt into a full request by a named adaptation (everything needed is in the log, F-068), or left out with only `create` records replayed? Whether Claude Code continues threads under the API key is not known yet.
4. `truncate-tool-result`: in a single-case recording the last record's request is a `continue` request, so the mutation would act on a request that already lacks the conversation. Intended?

## Suggestions
- T2 could also require each `tool_result` content to equal the CLI `user` event's (sha256 equal 14 of 14, F-072): a check of tool output against a second source.
