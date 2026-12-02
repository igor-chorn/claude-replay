# Task 011 — Category A on `dev` and `confirm`; adapted-replay probe

Read `docs/DECISIONS.md` (section "2026-12-02 (after report 010)") and, in
`docs/PLAN.md`, "Models", "Category gate" and "Replay rules". Report 010 is
accepted; its two open questions are answered there.

This task spends the owner's API credits. The budget below is a hard limit.

## Goal

1. Learn whether the API accepts an adapted replay of a subscription
   recording.
2. Meet the category gate for category A: a full matrix on `dev` and a short
   matrix on `confirm`, both recorded with the API key.

## Part 0 — offline follow-ups

- `inventory` and the model check as now worded in "Models": only a `main`
  request with another model, or a response that names neither the asked id
  nor that id plus a date suffix, is a problem; other classes are listed.
- `compare_replay` refuses an extract that `verify` has not passed, with the
  same conditions as `replay`.
- Tests for both.

## The three parts are independent

Each part goes as far as its own conditions allow. A stop in one part does
not cancel the others. Inside a part, the order is fixed:
record → `extract` → `verify` → `replay` → `compare_replay`.

**If `verify` has a FAIL, that part stops before `replay`.** Describe the
FAIL as in task 005 (structure only) and, if it is a T2 difference or a new
type that the rules do not cover, propose the rule under "Open questions".
Do not change rules or known-type lists to get past it — except that a new
endpoint may be added to the class table with a finding, as before.

## Part 1 — adapted-replay probe (subscription recording, `dev`)

1. `run_case A1-A5 --auth subscription --model dev`
2. `extract`, `verify`.
3. `replay --record 1 --adapt oauth-to-key`
4. If the answer is 200 with a complete stream: `replay --all --adapt
   oauth-to-key`, then `compare_replay`.
   If it is rejected: record the status and the error type and message
   verbatim, and end this part. Do not add adaptation steps.

## Part 2 — `dev`, full matrix (key recording)

1. `run_case A1-A5 --auth key --model dev`
2. `extract`, `verify`.
3. `replay --all --attempts 3`
4. `replay --record 5 --mutation drop-last-exchange`
   `replay --record 5 --mutation halve-system-message`
5. `compare_replay`

## Part 3 — `confirm`, short matrix (key recording)

1. `run_case A1-A5 --auth key --model confirm`
2. `extract`, `verify`.
3. `replay --all`
4. `compare_replay`

## Budget (hard limit)

- Recordings: one per part. One extra key recording in total, only if a run
  was invalid for a reason you can name.
- `replay` requests: Part 1 at most 6, Part 2 at most 17, Part 3 at most 5;
  plus at most 2 repeats in total for 429/529. 30 at most altogether.
- Nothing else touches the API. Your own session stays on its usual login.

## Acceptance criteria

- Part 0: tests pass offline; the nine old recordings still pass `verify`,
  and `compare_replay` still gives the 42 rows on the old key recording.
- Each part: executed to its end, or stopped at a named condition.
- The report gives, per part: the `inventory` head lines (auth, model asked,
  models seen), the `verify` rows, and the `compare_replay` table as row id,
  result and numbers. If the tables do not fit the 40 lines, put them in
  `tasks/011-category-a-dev-confirm.tables.md` and keep the report itself
  short; the same content rules apply to that file.
- The report ends with one line per gate item: met or not met, and why.
- HOWTO updated where anything changed. Secret check passes on the staged
  diff, the report and the tables file; nothing from `logs/` is committed.

## Record in docs/FINDINGS.md

Per model (`dev`, `confirm`), compared with the `claude-fable-5-2` key
recording (F-042–F-047):

- model in requests and responses (exact id strings), request classes, number
  of inference requests per step;
- `anthropic-beta` values, top-level body keys, the `thinking` field (present,
  its keys), `output_config`, `context_management`, number of tools, sizes of
  the system blocks, billing-line fields;
- whether any response has a thinking block, and whether any request echoes
  one;
- usage per request and what is read from cache (compare with F-046);
- which T2 rules applied per pair;
- new SSE event, block or delta types, new CLI event types.

For the replays:

- D1 and D2 per attempt as in F-048, F-049; D3 and D4 per record as in F-055;
  K as in F-053; the age of each recording when replayed.

For the adapted probe:

- status of each attempt; on rejection the error type and message verbatim;
- on success: `D2a` — the three input-side numbers and the total next to the
  original's; whether the total is equal; anything in the response that a
  strict replay does not have;
- what in the subscription request differs from the key request of the same
  model (beta values, body keys), so that a rejection can be traced.

## Out of scope

New adaptation steps, new rules, `claude-fable-5-2`, other categories.
