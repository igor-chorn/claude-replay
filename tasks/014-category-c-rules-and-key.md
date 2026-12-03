# Task 014 — Category C: rules R6, R7, T4; key recordings; first tool-call replay

Read `docs/DECISIONS.md` (section "2026-12-02 (after report 013)") and, in
`docs/PLAN.md`, rows T2 and T4 of the checks table, rules R6 and R7, and the
stages of category C, and in "Replay rules" the paragraph on ids. Report 013
is accepted; questions 1 and 2 are answered there. Question 3 is answered by
the owner's principle of 2026-12-03 (section "autonomous replay session" of
the decisions, and `CLAUDE.md` rule 9): a replay sends nothing the model or
the server produced in the recorded session, tool results excepted. Replaying
anything but the first record of a chain is therefore task 015, not this one.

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
4. **`replay` sends only the first record of a chain.** The listing shows
   for each record its kind (`create`, `continue`) and whether it can be
   sent. Any other record is refused, with the reason: a later `create`
   record carries recorded answers and ids as history, a `continue` record
   names a message of the recorded session; both need the session replay,
   which does not exist yet. There is no flag to override this. `--all`
   sends what can be sent and says how many records it left out.
   `--mutation` and `--adapt` keep working on a first record.
   The stored replays of earlier tasks stay on disk and `compare_replay`
   still reads them.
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
- **Where each part of a request comes from** — task 015 is built on this
  list. For a first `create` request, a later `create` request and a
  `continue` request, by JSON path:
  - what the client supplies and repeats unchanged (system blocks, tools,
    settings);
  - what the client supplies anew with each step (the prompt, system-role
    messages, cache markers);
  - what the model produced earlier and the client sends back (assistant
    messages: text, thinking with signature, `tool_use`);
  - tool results;
  - ids made by the server (message ids, request ids, `tool_use` ids): each
    field, and which earlier response or header its value comes from;
  - ids and counters made by the client (session id, prompt id, turn index,
    the hash in the billing line): each field, how long a value lives (one
    request, one step, the session), and where else the same value appears
    (request headers, `metadata`);
  - which of the ids in `messages` point at a block of the same body.
  Names, paths and lifetimes only, no values.
- **The `create` replay**: D1, D2, and whether the model called the same tool
  (name) with the same input (yes/no) as in the recording.
- **T4**: equal in how many of how many, per recording.
- Rule counts per pair in the new recordings.

## Out of scope

Sending a `continue` record in any form, the session replay (task 015), the
mutation `truncate-tool-result`, the full matrix, `confirm`, other categories.
