# Task 016 — S2 for every request, coverage, and the `confirm` runs

Read `docs/DECISIONS.md` (section "2026-12-03 (after report 015)") and, in
`docs/PLAN.md`, checks S2 and SC and "Category gate". Report 015 is accepted;
questions 2 and 3 are answered in the decisions, question 1 is with the owner:
the gate is reported under both wordings until the owner decides.

This task spends the owner's API credits, on `claude-sonnet-5-5`. The budget
is a hard limit.

## Part A — offline

1. **S2** as now worded in the plan: every request of a session is judged.
   First request: the recorded total. Later request: the recorded total at
   that place of the script, plus the output tokens of the session's own
   answers so far, minus the output tokens of the recorded answers up to that
   place. One row per session; the reason gives how many requests were
   judged and, for a FAIL, the place, the expected and the found total.
2. **SC**, one row per run: every place of the script was sent in at least
   one session of the run (adapted sessions counted for `SCa` only). The
   reason lists the places no session reached, or says "all N places".
3. A step that ended early is not a divergence. The places of that step that
   the session did not send are not reached, for SC.
4. Tests for all three, and `compare_replay` again on the four runs of task
   015. Expected: every S2 row PASS under the new wording; SC PASS on
   `A1-A5`, on `C1-C5` with the key and on the adapted `C1-C5`. Say what `C4`
   gives.

## Part B — `confirm`, category A

On the existing recording `logs/20261202T120357Z-A1-A5` (sonnet, key):

1. `replay --session` — one session.
2. `compare_replay`.

## Part C — `confirm`, category C

1. `run_case C1-C5 --auth key --model confirm`
2. `extract`, `verify`, `inventory`. A FAIL ends this part before any replay:
   describe it by structure, change no rule.
3. `replay --session` — one session.
4. If that session left places of the script unreached: one more session.
5. `compare_replay`.

A rejected request ends its session and is reported with the status and the
error type and message verbatim; change nothing to get it accepted.

## Budget (hard limit)

- 1 recording with the key on `confirm`, plus 1 repeat if the run was
  invalid for a reason you can name.
- At most 27 `replay` requests: Part B up to 5, Part C up to 20, and 2
  repeats for 429/529.
- Nothing else touches the API.

## Acceptance criteria

- Part A: tests pass offline; the earlier recordings still pass `verify`.
- Parts B and C: executed, or stopped at a named condition.
- The report gives for each run the outcome of every step in every session
  and the S and SC rows with their numbers. Tables in
  `tasks/016-gate-a-and-c.tables.md`.
- The report ends with the category gate for A and for C, both items, each
  condition met or not met, and item 1 under both wordings of the plan.
- Nothing a tool or the model printed appears in the report, tables or
  findings. HOWTO updated. Secret check passes; nothing from `logs/` is
  committed.

## Record in docs/FINDINGS.md

- **The rule of F-083 on sonnet**: in how many of how many later requests it
  holds; the differences; whether thinking blocks in the answers change it.
- **Category C on `confirm`**: requests per step, tools called, `continue`
  requests, rule counts per pair, T4, compared with `dev` (F-074–F-076).
- **Session outcomes on sonnet**: per step, follows / ended early / diverged;
  kind and place of any divergence; tool inputs identical to the recorded
  ones; compared with haiku (F-084).
- **Coverage** per run, for the task 015 runs and the new ones.
- Tokens spent, and the cost the CLI reports for the recording.

## Out of scope

More sessions on the `dev` recordings, a new gate wording, executing tools,
other categories.
