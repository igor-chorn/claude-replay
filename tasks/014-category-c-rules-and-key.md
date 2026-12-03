# Task 014 — Category C: rules R6, R7, T4; key recordings; first tool-call replay

Read `docs/DECISIONS.md` (section "2026-12-02 (after report 013)") and, in
`docs/PLAN.md`, rows T2 and T4 of the checks table, rules R6 and R7, and the
stages of category C, and in "Replay rules" the paragraph on ids. Report 013
is accepted; questions 1 and 2 are answered there. Question 3 is answered by
the owner's rule of 2026-12-03 (section "2026-12-03" of the decisions): a
replay never refers to a message of the recorded session. So a `continue`
record is **not** sent as recorded, in this task or later; replaying a tool
loop is task 015.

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
4. **`replay` listing** shows the kind of each record. A `continue` record
   cannot be sent: the tool refuses and says that such a request names a
   message of the recorded session and needs the session replay, which does
   not exist yet. There is no flag to override this. `--all` skips
   `continue` records and says how many it skipped.
5. **`run_case`** removes the files the fixture created from the scratch
   directory after the last listing; `--keep-scratch` keeps them. Files the
   session itself created stay.
6. **`run_case --logdir DIR`**, for the owner's manual runs. The option
   exists as `--logs-dir`; make `--logdir` its name in the help and the HOWTO
   and keep `--logs-dir` working. The run directory is `DIR/<run-id>/`; `DIR`
   is created if missing. Refuse, before anything starts, a `DIR` that lies
   inside this repository and is not ignored by git: a recording must never
   become committable. The last line the tool prints is the path of the run
   directory. `inventory`, `extract`, `verify`, `replay` and `compare_replay`
   already take that path; make sure none of them assumes `logs/`.
   HOWTO: a short section on manual runs — record into a directory of one's
   own, then the same pipeline on the printed path — with a note that such
   runs are the owner's and are not evidence for a category gate.
7. **Tests**: `--logdir` outside the repository; inside `logs/`; inside the
   repository elsewhere (refused); the printed path. R6 and R7 pass on
   synthetic chains built to match, and FAIL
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

## Part C — one replay of a tool-calling record (1 request)

On the `C1-C5` key recording:

1. `replay --record 1` — the first record of the chain, a `create` request,
   strict. It is the start of a chain, so it carries no id of an earlier
   message.
2. `compare_replay`.

Nothing else is sent. No `continue` record, on any recording.

## Budget (hard limit)

- 2 recordings with the key, plus 1 repeat if a run was invalid for a reason
  you can name.
- 1 `replay` request, plus 1 repeat for a 429 or 529.
- No subscription recording is needed; the key file is used by the tools only.

## Acceptance criteria

- Part A as stated above.
- Part B: both recordings exist; `verify` rows in the report as id and result.
- Part C: the one request sent; its status, the three input-side numbers and
  the total next to the original's, and the D rows.
- Tables in `tasks/014-category-c-rules-and-key.tables.md` if they do not fit.
- Nothing a tool printed appears in the report, tables or findings. HOWTO
  updated. Secret check passes; nothing from `logs/` is committed.

## Record in docs/FINDINGS.md

- **Threads with the key**: does Claude Code send `continue` requests under
  the API key? Shape against the subscription's (F-067): keys, `thread`,
  `data_flow`, headers, sizes.
- **Key vs subscription in category C**: number of requests per step, tools
  offered, usage per request.
- **Ids in the requests**: for a `create` and a `continue` request, every
  field whose value is an id made by the server in this session (message
  ids, request ids, `tool_use` ids), by JSON path, and which earlier response
  or header each one comes from. Which of them sit in `messages` and point at
  a block of the same body, and which point outside the body. Task 015 needs
  this list.
- **The `create` replay**: D1, D2, and whether the model called the same tool
  (name) with the same input (yes/no) as in the recording.
- **T4**: equal in how many of how many, per recording.
- Rule counts per pair in the new recordings.

## Out of scope

Sending a `continue` record in any form, the session replay (task 015), the
mutation `truncate-tool-result`, the full matrix, `confirm`, other categories.
