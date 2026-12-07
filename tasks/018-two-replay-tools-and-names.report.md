# Report 018 — Two replay tools, fewer options, names
Status: done

## Done
- `tools/replay_autonomous` (`--damaged`, `--attempts`) and `tools/replay_verbatim` (`--record K`, `--attempts`); both take `--force`, `--key-file`, `--max-requests` (default 200), `--list`. `tools/replay` is removed, no wrapper.
- `tools/replaying.py`: what the two share (extract and manifest reading, the `verify` gate and `--force`, the key, one request sent and stored, the adaptation, the first lines, option parsing). Neither tool imports the other.
- Removed `--all`, `--adapt`, `--mutation`, `--busy-wait`, `--timeout`; the waits are constants (60 s, 600 s); `--base-url` is hidden. A subscription recording is adapted without a flag and the line after the first says so and names the change. Verbatim requests are never damaged; `drop-last-exchange` is gone from the sending side.
- `cli_output/NN/` written by `run_case`; every reader takes `cli_output/` or `steps/`, both present is exit 2. `NNN.response.sse.jsonl`, `format_version` 4, an older extract refused with "run tools/extract again".
- Roles `dev-model`, `confirm-model`, `top-model` in `run_case` (`--model`, `--list`, manifest); `dev` and `confirm` refused with the new name; old manifests read as the same roles, `inventory` prints the new spelling.
- `extract` line: `response=1234 B (gzip)`, pinned by a test.
- `docs/HOWTO.ru.md`: pipeline, both tools and their options, `--list`, adaptation without a flag, `cli_output/`, `sse.jsonl`, format 4, the three roles and what `top-model` is for.
- All 22 extracts under `logs/` made again in format 4 (ignored by git).

## Verified
- Tests: 517 pass offline (490 before). Per file: replay_verbatim 66, replay_autonomous 54, replaying 30 (128 items in the two old files), extract_verify 41 (38), run_case 25 (23).
- Of the 92 test functions of the old `test_replay.py` and `test_session.py`: 61 kept under their names, 3 moved to the tests of the shared module, 18 rewritten under a new name for the new options, 10 dropped with their option: 4 on `drop-last-exchange`, 2 on a verbatim mutation, 2 on `--adapt` refused for a key recording, 2 on the choice of the way by a flag. One parametrized test now checks that every removed option is refused by both tools.
- Required tests present: verbatim without `--record` (only `create`, `continue` count printed), `--record K` on a `continue` record, `--list` makes no request (both tools), `--max-requests` default, adapted without a flag with `a` rows, `--damaged` (one request; refused by `replay_verbatim`), `cli_output/` and `steps/`, roles, format 4 and a refused format 3.
- `verify` on every recording under `logs/`: 22 of 22 with the rows and rule counts they had (275 rows, 0 FAIL; only the index sha256 in T1 differs).
- `compare_replay` on the 9 runs with replays: 9 of 9 with the same ids and results (301 rows; the FAIL rows are the D1c rows of rejected `continue` records, as after task 017).
- Builder check of F-080: 89 of 89 recorded requests byte for byte, 22 recordings.
- `--list`, key recording `C1-C5`: verbatim 5 `create` records, 5 `continue` left out, would send 5; autonomous 10 places, 4 sessions stored, would send up to 10. Subscription recording `C1-C5`: same counts, the `adapted:` line, 0 attempts and 1 session stored. Exit 0, nothing sent, nothing written.
- Old names: none left in `tools/`, `tests/`, HOWTO except where old data is read or a removal is stated: `CLI_OUTPUT_DIRS` and `OLD_MODEL_ROLES` in `tools/extracted.py`; the refusal text in `run_case`; `session/`, `replay/` and the stored `mutation` field (K rows) in `compare_replay`; the tests of these and of the removed options; one HOWTO sentence listing the removed options, and its notes on `steps/` and the old role names.
- Secret check on the staged diff: no match. Nothing from `logs/` or `my-logs/` is staged.

## Deviations
- `--list` plans exactly as sending does, so it refuses with the same line and exit 2 where sending would.
- The list has a `step` column besides the columns the task names.
- Kept as they were, so stored files stay readable: the index key `response_events` (only the file name changed) and the stored field `mutation` (`halve-system-message` for `--damaged`, null otherwise).
- The size print of 2026-12-07 (made outside a task) had no space before the encoding; fixed here.

## Findings
None.

## Open questions
- `docs/FINDINGS.md` entries of earlier tasks still name `tools/replay` and the removed options (19 lines). Left as history; say if they should be reworded.
- The extracts in the owner's `my-logs/` are format 3 and are refused until `extract` and `verify` are run on them again.

## Suggestions
- None.
