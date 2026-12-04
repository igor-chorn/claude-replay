# Task 016 — S2 for every request, coverage, the `confirm` runs, replay options

Read `docs/DECISIONS.md` (sections "2026-12-04" and "2026-12-03 (after report
015)"), `CLAUDE.md` rule 9 (reworded), and in `docs/PLAN.md`: checks S2 and
SC, "Category gate", and in "Replay rules" the items "Two ways to replay",
"Verbatim replay" and "Every tool says first where its output goes". Report
015 is accepted; all three open questions are answered: the gate asks for
coverage, and sending recorded requests as they are comes back as an option.
The two ways now have their own flags: `--autonomous` (what task 015 built
as `--session`) and `--verbatim` (what earlier tasks called literal or
record-by-record replay).

This task spends the owner's API credits, mostly on `claude-sonnet-5-5`. The
budget is a hard limit.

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
4. **Replay options reworked**, as the plan words them:
   - `replay <run-dir> --autonomous [--attempts N] [--mutation
     halve-system-message] [--adapt …]` — what `--session` did. `--session`
     is removed, no alias.
   - `replay <run-dir> --verbatim (--record K | --all) [--attempts N]
     [--mutation NAME] [--adapt …]` — recorded requests as they are. Lift the
     limit of task 014: any record of the main chain may be sent, `continue`
     records included. `--record` and `--all` without `--verbatim` are an
     error that names the flag.
   - `--autonomous` and `--verbatim` together are an error; `replay
     <run-dir>` alone lists and sends nothing; `--max-requests` as before.
   - Output: `<run-dir>/replay_autonomous/<n>/…` and
     `<run-dir>/replay_verbatim/<record>/<attempt>/…`. The directories of
     earlier runs (`session/`, `replay/`) are not renamed; `compare_replay`
     reads both the old and the new names.
   - For every verbatim request that carries recorded material the tool
     prints, and stores with the attempt, how many recorded assistant
     messages, thinking signatures and server-made ids it carries, and for a
     `continue` record that it names a message of the recorded session. In a
     batch, a rejected `continue` record does not stop the batch; a rejected
     `create` record does. The listing shows every record with its kind.
5. **First line of output**: every tool that writes says where, as worded in
   the plan — `created dir <path>` or `created file <path>` (`updated` when
   the path existed), before anything else. `run_case`, `extract`, `verify`,
   `replay --verbatim`, `replay --autonomous`, `compare_replay`. The path is
   printed as the user gave the run directory (relative stays relative).
   `run_case` keeps printing the run directory as its last line too.
6. **`compare_replay` for verbatim `continue` attempts**: rows `D1c.<record>.
   <attempt>`, `D2c…`, `D3c.<record>`, counted apart; D1c PASS means accepted
   with a complete stream; D2c compares the input total with the recorded
   one; D3c as D3. Verbatim attempts of `create` records keep their D rows.
7. Tests for all six, and `compare_replay` again on the four runs of task
   015. Expected: every S2 row PASS under the new wording; SC PASS on
   `A1-A5`, on `C1-C5` with the key and on the adapted `C1-C5`. Say what `C4`
   gives.

## Part B — `confirm`, category A

On the existing recording `logs/20261202T120357Z-A1-A5` (sonnet, key):

1. `replay --autonomous` — one session.
2. `compare_replay`.

## Part C — `confirm`, category C

1. `run_case C1-C5 --auth key --model confirm`
2. `extract`, `verify`, `inventory`. A FAIL ends this part before any replay:
   describe it by structure, change no rule.
3. `replay --autonomous` — one session.
4. If that session left places of the script unreached: one more session.
5. `compare_replay`.

A rejected request ends its session and is reported with the status and the
error type and message verbatim; change nothing to get it accepted.

## Part D — verbatim replay, live (20 requests)

1. On `logs/20261203T110919Z-C1-C5` (haiku, key, a day old): `replay
   --verbatim --all`,
   one attempt — 10 requests, 5 `create` and 5 `continue`.
2. On the `confirm` recording of Part C, after its sessions: `replay
   --verbatim --all`,
   one attempt — 10 requests.
3. `compare_replay` on both.

A rejected `continue` record is an expected outcome: record the status and
the error type and message verbatim and go on.

## Budget (hard limit)

- 1 recording with the key on `confirm`, plus 1 repeat if the run was
  invalid for a reason you can name.
- At most 47 `replay` requests: Part B up to 5, Part C up to 20, Part D up to
  20, and 2 repeats for 429/529.
- Nothing else touches the API.

## Acceptance criteria

- Part A: tests pass offline; the earlier recordings still pass `verify`.
- Parts B and C: executed, or stopped at a named condition.
- The report gives for each run the outcome of every step in every session
  and the S and SC rows with their numbers. Tables in
  `tasks/016-gate-a-and-c.tables.md`.
- The report ends with the category gate for A and for C, both items, each
  condition met or not met, as now worded in the plan.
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
- **Verbatim replay of `continue` records**: accepted or rejected, per record,
  on the day-old recording and on the fresh one, with the age each time; on
  rejection the error type and message verbatim; on acceptance the input
  total against the recorded one, the kind of decision against the recorded
  one, and anything in the response a session's `continue` request does not
  get.
- **Verbatim replay of later `create` records in category C**: D1, D2, and
  whether the model calls the recorded tool with the recorded input.
- Tokens spent, and the cost the CLI reports for the recording.

## Out of scope

More sessions on the `dev` recordings, executing tools, rebuilding a
`continue` record into a full request, other categories.
