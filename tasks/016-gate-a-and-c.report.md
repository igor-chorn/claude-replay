# Report 016 — S2 for every request, coverage, the `confirm` runs, replay options
Status: partial — Part A done; Part B done; Part C stopped at the named condition (`verify` FAIL on the new recording, before any replay); Part D.1 done, D.2 not sent (`replay` refuses that recording). Spent: 1 recording, 15 of 47 replay requests (B 5, D.1 10), no repeat.

## Done
- `replay --autonomous` (was `--session`, removed) and `replay --verbatim (--record K | --all)`: any record is sent as recorded, `continue` included; what a verbatim request carries of recorded material is printed and stored; a rejected `continue` record does not stop a batch, a rejected `create` record does. Output in `replay_autonomous/` and `replay_verbatim/`; the old `session/` and `replay/` are still read, and new numbers go on after them.
- `compare_replay`: S2 judges every request by the rule of F-083; row SC (SCa); rows D1c, D2c, D3c for `continue` attempts; six counts kept apart.
- First line `created|updated dir|file <path>` in `run_case`, `extract`, `verify`, `replay`, `compare_replay`.
- The `confirm` recording of C1-C5: `logs/20261204T105446Z-C1-C5`. HOWTO updated. Tables: `tasks/016-gate-a-and-c.tables.md`.

## Verified
- Tests: 463 pass offline (446 before). All 20 earlier recordings pass `verify` with the rows they had.
- The four runs of task 015 judged again: every S2 row PASS (54 requests judged, none off); SC PASS on `A1-A5`, on `C1-C5` with the key and on the adapted `C1-C5`. `C4` gives SC PASS too: 4 of 4 places (sessions sent 4, 4 and 3).
- Part B, `A1-A5` on sonnet: one session, 5 of 5 requests accepted, 5 of 5 steps follow; S1, S2, SC PASS, S3 PASS ×5, S4 SKIP. The rule of F-083 holds in 4 of 4 later requests.
- Part C: recording valid (5 steps exit 0, auth kind as asked), `inventory` clean; `verify` 27 rows, 24 PASS, 3 FAIL: T2.4, T2.6, T2.8. In each, one difference no rule covers: a `tool_result` block sent with a cache marker stands in the next step's history without it (F-093). No rule changed, nothing replayed.
- Part D.1, `C1-C5` on haiku, a day old: 5 `create` records accepted, D1 and D2 PASS ×5, the recorded tool in 5 of 5, the recorded input in 1 of 5. 5 `continue` records rejected: HTTP 404, `not_found_error`, "No thread state was found for the requested `previous_message_id`. Replay the full conversation with `thread: {"type": "create"}` to start a new Thread."
- Secret check on the staged diff, this report and the tables: no match; nothing from `logs/` staged.

## Deviations
- S2: a request sent after the session left out a place of the script (a step that ended early) is counted and named, not judged: its conversation lacks the recorded tool results, so the recording predicts no total. It has not occurred on real data. SC counts a place when the API looked at the request (not a 429 or 529); a damaged session does not count.
- `--verbatim --record K` takes any record of the extract, as before, not only those of the main chain. A batch in which only `continue` records were rejected exits with 0. A mutated `continue` attempt would get a `Kc` row; adapted ones `D1ca`, `D2ca`, `D3ca`.
- `run_case` printed the run directory first of four lines; it is now the last line. A session or attempt number found in both the old and the new directory is a FAIL row.
- Part D.2 was not sent: `replay` refuses a recording whose `verify` has a FAIL, and I did not go around it.

## Findings
- F-091 — The rule of F-083 holds on sonnet (4 of 4), and on haiku in 37 of 37 requests that follow a thinking block
- F-092 — Category C on sonnet with the key: the same loop; system-role messages stop after the second prompt
- F-093 — A cache marker on a `tool_result` block is gone when the block comes back as history; no rule covers it
- F-094 — Session outcomes on sonnet: category A follows in 5 of 5 steps; category C has no session
- F-095 — Coverage: every place sent in at least one session, in all five runs
- F-096 — Verbatim `continue` records a day old: 5 of 5 rejected, 404 `not_found_error`
- F-097 — Verbatim later `create` records in category C: accepted, recorded totals, recorded tool 5 of 5
- F-098 — Tokens and the CLI's cost (0.1936 USD for the sonnet recording)

## Open questions
1. F-093: should a rule cover a `tool_result` block that loses its cache marker in history (R2 covers this for a prompt and a system-role message)? With it the stored sonnet recording can be verified again offline, without a new recording; the sessions (20 requests) and D.2 (10) are unspent.
2. Is "not judged" right for S2 after a step that ended early, or should such a session fail?
3. Whether a `continue` record is rejected because of its age is open: the fresh attempt was D.2.
4. D3.1 on `C1-C5` is now FAIL (two attempts, the recorded tool with another input). D3 asks for an identical input; keep that for tool calls?

## Suggestions
- Owner, 2026-12-03: name the assembled answer `NNN.response.message.json` instead of `NNN.message.json`, beside `NNN.response.sse` and `NNN.response.events.jsonl`. It touches `extract`, `verify`, `replay`, the tests and the HOWTO, and every stored extract has to be made again.

## Category gate
- **A: met.** Item 1 (`dev`): key recording, `verify` 17 rows PASS, three sessions, S1 and S2 PASS in all three, SC PASS (5 of 5 places), SK PASS — met. Item 2 (`confirm`): key recording, `verify` 17 rows PASS, one session, S1 and S2 PASS — met; SC PASS reported.
- **C: not met.** Item 1 (`dev`): key recording, `verify` 27 rows PASS, three sessions, S1 and S2 PASS in all three, SC PASS (10 of 10 places), SK PASS — met. Item 2 (`confirm`): key recording — met; `verify` all PASS — not met (3 FAIL); replayed as a session — not met; S1 and S2 PASS — not met (no session).
