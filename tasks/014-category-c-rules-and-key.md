# Task 014 — Category C: rules R6, R7, T4; key recordings; thread probe

Read `docs/DECISIONS.md` (section "2026-12-02 (after report 013)") and, in
`docs/PLAN.md`, rows T2 and T4 of the checks table, rules R6 and R7, and the
stages of category C. Report 013 is accepted; questions 1 and 2 are answered
there, questions 3 and 4 wait for what this task finds.

This task spends a little of the owner's API credits. The budget is a hard
limit.

## Part A — offline

1. **T2 by kind of request.** A `create` request is checked by R7, a
   `continue` request by R6, both as worded in the plan. R0, R2, R3, R4, R5
   keep applying where they did. The output counts the rules per pair and
   says which kind each request was. A request whose `thread.type` is
   neither value, or a chain that mixes requests with and without `thread`,
   is a FAIL.
2. **T4** as worded in the plan, one row per step that has tool results; a
   step without tool calls gives no row.
3. **`extract`**: the index says for each record whether it is `create` or
   `continue`, and for a `continue` record which records make up its
   conversation.
4. **`replay` listing** shows the kind of each record. Sending a `continue`
   record needs the explicit flag `--as-recorded`; without it the tool
   refuses and says why (the request is not self-contained). `--all` skips
   `continue` records and says how many it skipped.
5. **`run_case`** removes the files the fixture created from the scratch
   directory after the last listing; `--keep-scratch` keeps them. Files the
   session itself created stay.
6. **Tests**: R6 and R7 pass on synthetic chains built to match, and FAIL
   naming the rule after each of: a wrong `previous_message_id` in `thread`;
   a `tool_result` id that no `tool_use` of the previous response has; a
   missing or extra `tool_result`; results out of order; `tools` present in a
   `continue` request; a `system` block besides the billing line; a `create`
   request whose rebuilt conversation lacks one tool exchange, or has one
   character changed in an echoed `tool_use` input or in a `tool_result`.
   T4: equal, unequal, a CLI event with no request, a request result with no
   CLI event.

Acceptance for Part A: tests pass; the six category C recordings of task 013
pass every `verify` row; every category A recording passes with the same rule
counts per pair as before (R7 must give what the old rule gave).

## Part B — the same cases with the API key

1. `run_case C4 --auth key --model dev` — the case with the longest loop.
2. `run_case C1-C5 --auth key --model dev`
3. `extract`, `verify`, `inventory` on both.

If `verify` has a FAIL, describe it as in task 013, do not change a rule, and
skip Part C for that recording.

## Part C — thread probe (at most 4 requests)

On the `C1-C5` key recording, right after it is made:

1. `replay --record 1` — a `create` record, strict. Expected: accepted.
2. `replay --record 2 --as-recorded` — a `continue` record, sent exactly as
   recorded.
3. If step 2 was accepted: the same once more.
4. `compare_replay`.

On the `C4` key recording, at least 10 minutes after it was made:

5. `replay --record 2 --as-recorded`.

A rejection in steps 2, 3 or 5 is a result, not a stop: record the status and
the error type and message verbatim and go on. A rejection in step 1 stops
Part C.

For `compare_replay`: an as-recorded `continue` attempt gets rows of its own
(`D1c`, `D2c`, `D3c`), kept apart from strict rows, and counted separately in
the header. Add nothing else.

## Budget (hard limit)

- 2 recordings with the key, plus 1 repeat if a run was invalid for a reason
  you can name.
- 4 `replay` requests, plus 1 repeat for a 429 or 529.
- No subscription recording is needed; the key file is used by the tools only.

## Acceptance criteria

- Part A as stated above.
- Part B: both recordings exist; `verify` rows in the report as id and result.
- Part C: executed as far as its conditions allow; every attempt's status,
  and for an accepted one the three input-side numbers and the total next to
  the original's.
- Tables in `tasks/014-category-c-rules-and-key.tables.md` if they do not fit.
- Nothing a tool printed appears in the report, tables or findings. HOWTO
  updated. Secret check passes; nothing from `logs/` is committed.

## Record in docs/FINDINGS.md

- **Threads with the key**: does Claude Code send `continue` requests under
  the API key? Shape against the subscription's (F-067): keys, `thread`,
  `data_flow`, headers, sizes.
- **Key vs subscription in category C**: number of requests per step, tools
  offered, usage per request.
- **A `continue` request sent again**: status; on rejection the error type
  and message verbatim; on acceptance the usage next to the original's, the
  `stop_reason` and block types, whether the answer is a text or another tool
  call, and the response headers by name against a strict replay. The same
  for the second sending and for the one after 10 minutes, with the age of
  the recording each time.
- **The `create` replay**: D1, D2, and whether the model called the same tool
  (name) with the same input (yes/no) as in the recording.
- **T4**: equal in how many of how many, per recording.
- Rule counts per pair in the new recordings.

## Out of scope

Rebuilding a `continue` request into a full one, the mutation
`truncate-tool-result`, the full matrix, `confirm`, other categories.
