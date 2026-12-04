# Task 017 — Rule R1, the `confirm` run of category C, verbatim `continue`

Read `docs/DECISIONS.md` (section "2026-12-04 (after report 016)") and, in
`docs/PLAN.md`, rule R1 and "Category gate". Report 016 is accepted as
`partial`; its four open questions are answered in the decisions. You were
right not to go around the `verify` gate.

This task spends the owner's API credits. The budget is a hard limit.

## Part A — offline

1. **R1** as worded in the plan: a `tool_result` block sent with a
   `cache_control` key stands in the history of a later `create` request
   without it. Counted per pair like the other rules. Nothing wider: another
   key, another kind of block, or a marker that appears where none was, stays
   a difference.
2. **The builder of the autonomous replay** follows the same rule, since it
   shares the code. The offline check of F-080 — fed with the recorded
   answers and ids, the builder gives back every recorded request byte for
   byte — must hold on every recording on disk, the sonnet recording of
   category C included. Report the count.
3. **D3** as the plan words it: `stop_reason`, block types and tool names in
   order decide; the tool input is compared and the number of attempts with
   an identical input is given in the reason. The same for D3c and S3.
4. **File name**: the assembled answer is `NNN.response.message.json`.
   `format_version` 3; an older extract is refused with the hint to run
   `extract` again. Make every stored extract again and verify it.
5. **S2**: a request sent after a step that ended early stays "not judged",
   counted and named in the reason.
6. **`--force`** (owner). When `replay` refuses because of `verify`, it says
   so in one line that names the way out:
   `cannot replay: verify failed on this recording (FAIL in T2.4, T2.6, T2.8). Run replay --force to send anyway.`
   With the matching wording when the verify result is missing ("verify has
   not been run") or belongs to another `index.json` ("verify is out of
   date").
   - `replay … --force` sends in those three cases, in both ways
     (`--autonomous`, `--verbatim`). Its first lines say that the run is
     forced and why `verify` did not pass.
   - `--force` overrides the `verify` gate only. A body file whose sha256
     differs from `index.json`, an unknown `format_version`, and the check
     before sending of an autonomous replay (no recorded model output, no
     recorded id) are not overridden.
   - Every attempt or session made this way stores `forced: true` and the
     state of `verify` at that moment (missing, out of date, or the failing
     row ids).
   - `compare_replay` refuses an unverified extract as before, with the same
     kind of message, and takes `--force` too. Forced attempts and sessions
     are marked in their rows and counted apart in the first line; a run
     judged with `--force` says so in its first lines.
   - Forced results never count for a category gate.
7. Tests for 1–4 and 6: each of the three refusals and its message; `--force`
   sends; what it does not override; the marks in the stored files and in
   `compare_replay`. Then `verify` on all recordings: the sonnet recording
   `logs/20261204T105446Z-C1-C5` must now pass every row, and no other
   recording may change a row or a rule count apart from R1 where it applies.
   `compare_replay` on the runs that have replays: say which rows changed
   (expected: `D3.1` of the haiku `C1-C5` back to PASS).

If the sonnet recording still has a FAIL after Part A, describe it and stop;
Part B is then not run. Do not use `--force` anywhere in this task: Parts B
and C are evidence and need a recording that passes `verify`.

## Part B — `confirm`, category C

On `logs/20261204T105446Z-C1-C5`, without recording again:

1. `replay --autonomous` — one session.
2. If it left places of the script unreached: one more session.
3. `compare_replay`.

## Part C — verbatim replay

1. On the same sonnet recording: `replay --verbatim --all` — 10 requests. Its
   `continue` records are hours old by now.
2. A new small recording: `run_case C4 --auth key --model dev`, `extract`,
   `verify`. Then, at once, `replay --verbatim --all` (its `create` record
   and its `continue` records).
3. At least 10 minutes after that recording was made: each `continue` record
   of it once more, `replay --verbatim --record K`.
4. `compare_replay` on both.

A rejected `continue` record is an expected outcome: record the status and
the error type and message verbatim and go on.

## Budget (hard limit)

- 1 recording with the key on `dev` (C4), plus 1 repeat if the run was
  invalid for a reason you can name.
- At most 45 `replay` requests: Part B up to 20, Part C up to 23 (10 on
  sonnet; up to 13 on the new haiku recording), and 2 repeats for 429/529.
- Nothing else touches the API.

## Acceptance criteria

- Part A: tests pass offline; every recording passes `verify`; the builder
  check holds on all of them.
- Parts B and C: executed, or stopped at a named condition.
- The report gives the outcome of every step in every session, the S and SC
  rows, and for Part C a table: record, kind, age at sending, status. Tables
  in `tasks/017-close-category-c.tables.md`.
- The report ends with the category gate for C, both items, each condition
  met or not met.
- Nothing a tool or the model printed appears in the report, tables or
  findings. HOWTO updated. Secret check passes; nothing from `logs/` is
  committed.

## Record in docs/FINDINGS.md

- R1: in which recordings and pairs it applies; that the builder check holds.
- **Category C on sonnet as an autonomous session**: acceptance; S2 with the
  rule of F-083 on `continue` and later `create` requests; outcome per step;
  kind and place of any divergence; tool inputs identical to the recorded
  ones; against haiku (F-084).
- **Verbatim `continue` records by age**: for every attempt the age of the
  recording, the status and, on rejection, the error type and message; on
  acceptance the input total against the recorded one, the decision against
  the recorded one, and what the answer's usage shows about the thread
  (cache read against the recorded request). Between which ages does the
  server stop answering?
- Verbatim later `create` records on sonnet: D1, D2, the recorded tool and
  input.
- Tokens spent; the CLI's cost for the new recording.

## Out of scope

New rules beyond R1, executing tools, other categories.
