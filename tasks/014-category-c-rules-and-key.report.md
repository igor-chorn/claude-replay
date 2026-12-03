# Report 014 — Category C: rules R6, R7, T4; key recordings; first tool-call replay
Status: done — 2 recordings with the key (2 allowed, no repeat), 1 replay request (1 allowed, no repeat). No `continue` record was sent.

## Done
- `verify` T2 by kind: a `create` request by R7, a `continue` request by R6; each row says both kinds and the rule. A `thread.type` that is neither fails its pair; a chain with `thread` in some requests only, or not starting with `create`, fails `T2.0`.
- `verify` T4: row `T4.<step>` for every step with tool results.
- `extract`: per record `kind` and `conversation` (the records that hold its conversation); `format_version` is 2.
- `replay` sends only the first record of a chain; the listing shows kind and the reason for every other record; `--all` sends the first record of the main chain and says how many it left out. No flag overrides it.
- `run_case` removes the fixture's files after the last listing; `--keep-scratch` keeps them; manifest key `fixture_files_removed`.
- HOWTO updated. Tables: `tasks/014-category-c-rules-and-key.tables.md`.

## Verified
- Tests: 383 pass offline (330 before); every case of the task's list is covered (`tests/test_threads.py`).
- Six category C recordings of task 013: every row PASS (they had 17 FAIL). Eleven category A recordings: all PASS, rule counts identical in 26 of 26 pairs (old and new `verify.json` compared).
- `compare_replay` still reads the stored replays: 42, 42, 22 (adapted) and 20 rows, 0 FAIL, as before.
- Part B: C4 9 rows, C1-C5 27 rows, all PASS; `inventory` 0 problems (table 1).
- Part C: record 1, status 200; input / cache creation / cache read 2/5,471/13,524 recorded, 2/0/18,995 replayed, total 18,997 in both. D1.1.1 PASS, D2.1.1 PASS, D3.1 and D4.1 SKIP.
- Secret check on the staged diff, this report and the tables: no match; nothing from `logs/` staged.

## Deviations
- `format_version` went from 1 to 2, because `replay` now relies on `kind`. An older extract is refused with "run tools/extract again"; all recordings on disk were extracted and verified again.
- R7 also checks `data_flow.edges` (F-077). The plan's wording does not cover that list, and without it every `create` request after a loop fails under the subscription.
- R6 and R7 are counted once per part of the request they account for (`R6 x4` or `x5`, `R7 x1`). In category A, R7 accounts for nothing, so the counts there are unchanged.
- A chain without any `thread` key is checked by R7 throughout.
- T4: a tool result belongs to the step whose requests carry it first; later requests that repeat it as history are checked in that row. A step without tool calls of its own gets no row.
- The plan's rule "K mutations on the last record of the main chain only" is kept. With "first record only" a mutation can now be sent only for a run of one record.
- The `replay` listing exits 0 when the first record of the main chain can be sent. A `thread` with a key besides `type` and `previous_message_id` fails R6.

## Findings
- F-074 — With the API key Claude Code continues threads too; the `continue` request has the same shape, minus `data_flow`
- F-075 — Category C with the key against the subscription: same loop, one tool more on offer, the cache carried from request to request
- F-076 — `verify` on the category C recordings with R6, R7 and T4: every row passes, key and subscription
- F-077 — `data_flow.edges` of a `create` request is the previous `create` request's list plus the edges of the `continue` requests since
- F-078 — Where each part of a request comes from: first `create`, later `create`, `continue`
- F-079 — Strict replay of a tool-calling first record: accepted, same input total, same tool, another command

## Open questions
1. Should the edges rule of F-077 be written into R7 in the plan, or become a rule of its own?
2. K: with both rules in force no mutation can be sent for a scenario. Is that intended until task 015 rewords K?
3. For task 015: `cch` in the billing line is new in every request and found nowhere else (F-078), so a session replay cannot derive it. Send the recorded value, or leave the field out?
4. For task 015: `metadata.user_id` holds the session id next to the device and account ids. Is the session id replaced there too?

## Suggestions
- The scratch directories of the six task 013 runs are still in `/tmp/claude-replay-scratch` with their fixtures (about 17 MB each); the owner may remove them.
