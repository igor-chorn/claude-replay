# Report 017 — Rule R1, the `confirm` run of category C, verbatim `continue`
Status: done — 1 recording (C4, haiku) and 27 of 45 replay requests (B 10, C 17), no repeat for 429/529, nothing rejected except `continue` records. `--force` was not used.

## Done
- R1 in `verify` and in the autonomous builder (shared code).
- D3 and D3c decided by stop reason, block types and tool names in order; the number of attempts with an identical input is in the reason.
- The assembled answer is `NNN.response.message.json`; `format_version` 3; an older extract is refused with the hint to run `extract` again. All 21 stored extracts made again and verified.
- `--force` in `replay` and `compare_replay`: the one-line refusal that names it, the forced marks in stored files, rows of their own (`S1f`, `D1f`, …) and a `forced` count.
- Part B and Part C run. HOWTO updated. Tables: `tasks/017-close-category-c.tables.md`.

## Verified
- Tests: 490 pass offline (463 before); they cover items 1–4 and 6: the three refusals and their messages, `--force` sends, what it does not override (body sha256, format, manifest error, the check before sending, an unreadable `verify.json`), the marks in the stored files and in `compare_replay`.
- `verify` on all recordings: the sonnet recording passes all 27 rows, `R1 x1` in T2.4, T2.6, T2.8. The other 20 recordings: every row and rule count as before, R1 counted nowhere.
- Builder check of F-080: 85 of 85 recorded requests byte for byte on the 21 recordings, the sonnet one included; 89 of 89 with the new C4.
- `compare_replay` on the seven runs with replays: one row changed, `D3.1` of the haiku `C1-C5`, FAIL to PASS. No other status, no row id.
- Part B: one session on the sonnet recording, 10 of 10 requests accepted, all five steps follow, every place reached, so no second session. S1, S2 (10 requests judged), SC PASS; S3 PASS ×5; S4 SKIP.
- Part C: 17 attempts, table 4. `create` records: 6 of 6 accepted with the recorded input total. `continue` records: 0 of 11 accepted — 400 `invalid_request_error` at 7–10 s, 404 `not_found_error` at 10 min 40 s and at 43 min. Messages verbatim in the tables and in F-102.
- Secret check on the staged diff, this report and the tables: no match; nothing from `logs/` staged.

## Deviations
- The sonnet recording was 43 minutes old at Part C.1, not hours.
- An unreadable `verify.json` is refused with and without `--force`: the three states the task names are the only ones overridden. A manifest that records an error is not overridden either.
- A result judged by `compare_replay --force` marks every row as forced and counts it as forced only; its ids stay. Rows of attempts and sessions that `replay --force` sent have an `f` in the id whenever they are judged.
- The refusal line for `verify` is printed as the task words it, without the `replay: refused:` prefix the other refusals keep.

## Findings
- F-099 — R1 applies in three pairs of one recording; the builder gives back 85 of 85 recorded requests
- F-100 — Category C on sonnet as an autonomous session: 10 of 10 accepted, five steps follow, the rule of F-083 in 9 of 9
- F-101 — Verbatim later `create` records on sonnet: accepted, recorded totals, recorded tool 5 of 5, recorded input 3 of 5
- F-102 — A recorded `continue` request is never accepted verbatim: 400 seconds after the recording, 404 from 10 minutes on
- F-103 — Tokens and the CLI's cost (0.0023 USD for the new recording)

## Open questions
1. F-102: a `continue` record is refused at every age, fresh ones because the response it names "has already been continued". Should the plan and the HOWTO say that `--verbatim` is for `create` records, and D1c stay as a row that is expected to fail?
2. The server drops the thread state between 10 s and 10 min 40 s. Is a closer bound wanted? It costs one small recording and a few requests.

## Suggestions
- `my-logs/` in the repository root is not covered by `.gitignore`; its extracts are of format 2 and need `extract` and `verify` again.
- Added after the task, from the owner, 2026-12-04 and 2026-12-07 (nothing of it is implemented):
  - Rename the folder `steps/` of a run directory to `agent_output/`: it holds what `claude -p` printed in each step. It touches `run_case`, the shared reading of a run, the tests, the HOWTO and every stored recording.
  - Rename `NNN.response.events.jsonl` to `NNN.response.sse.jsonl`, to show that it is made from `NNN.response.sse`. A new `format_version`; every stored extract has to be made again.
  - Call the model roles `dev-model` and `confirm-model` everywhere instead of `dev` and `confirm` (`models.toml`, `run_case --model` and `--list`, the gate wording of the plan, the HOWTO, reports); `--model` takes `dev-model`, `confirm-model` or a full model id. The owner also asked whether the top model should be allowed: a full id passes `--model` already, a role for it is the planner's call.

## Category gate for C
- **Item 1, `dev` run (`C1-C5`, haiku): met.** A recording with the API key — met. `verify` all PASS — met (27 rows). Replayed three times as a session — met. S1 and S2 PASS in all three — met. SC PASS — met (10 of 10 places). SK PASS — met.
- **Item 2, `confirm` run (`C1-C5`, sonnet): met.** A recording with the API key — met. `verify` all PASS — met (27 rows). Replayed as a session — met (once). S1 and S2 PASS — met (10 requests). SC reported: PASS, 10 of 10 places.
- **Category C: the gate is met.** Nothing forced is among the evidence.
