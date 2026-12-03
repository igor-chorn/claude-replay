# Report 015 — Session replay
Status: done — 56 requests of 75 allowed (items 1, 2, 3, 5: 16, 19, 11, 10), no repeat for 429/529, nothing recorded. No request was rejected.

## Done
- `replay --session` (with `--attempts`, `--max-requests`, `--adapt`, `--mutation`, `--busy-wait`): the main chain replayed as a session of its own; new modules `tools/session.py` (script, request builder, check before sending, outcomes) and `tools/conversation.py` (R2 and R7 as code, shared with `verify`).
- Stored per session under `session/<n>/`: `session.json`, and per request `request.json` (place, sources of every part, the check, status, headers), `request.body`, `response.body`.
- `compare_replay`: rows `S1.<session>`, `S2.<session>` (with the table of later requests), `S3.<step>`, `S4.<step>`, `SK.<session>`, `a` rows for adapted sessions; four counts in the first line, the D rows unchanged.
- HOWTO updated. Tables: `tasks/015-session-replay.tables.md`.

## Verified
- Tests: 446 pass offline (383 before); every case of the task's list is in `tests/test_session.py` and `tests/test_compare_session.py`.
- Offline, on real data: fed with the recorded answers and ids, the builder gives back 75 of 75 recorded requests byte for byte, over all 20 recordings (F-080).
- All 20 recordings pass `verify` with rows identical to before; `compare_replay` reads the stored record-by-record replays as before (42, 22 adapted, 42, 20, 4 rows, 0 FAIL).
- Part B, A1-A5: 3 sessions, 5 of 5 steps follow in each; S1, S2 PASS ×3, S3, S4 PASS ×5, SK PASS (16,124 against 18,327).
- Part B, C1-C5: 3 sessions, 2, 6 and 10 requests; S1, S2 PASS ×3; all three diverged (step 1, 3, 5); S3 PASS in steps 1, 2, 4, FAIL in 3, 5; S4 SKIP; SK PASS (17,247 against 18,997).
- Part B, C4: 3 sessions; S1, S2 PASS ×3; two diverged at record 4, one ended early at record 3; S3 FAIL, S4 SKIP.
- Part C: one adapted session, 10 of 10 accepted, 5 of 5 steps follow; S1a, S2a PASS, S3a PASS ×5, S4a SKIP.
- Secret check on the staged diff, this report and the tables: no match; nothing from `logs/` staged.

## Deviations
- The check before sending lets an own answer pass that says exactly what a recorded one says (counted; it did not occur live); it refuses every assistant message the session did not receive itself. Recorded request ids are searched as far as the extract holds them (all but that of the last response).
- A fifth step outcome, `stopped`: a request of the step got no complete 200. Not counted in S3.
- `replay` repeats a 429/529 itself after `--busy-wait` seconds, since a session cannot be resumed; exit code 1 when a request got no complete 200, 3 when a body was not sent.
- Row ids are `SK.<session>`; a row `session.<n>.summary` appears if `session.json` disagrees with the stored responses. S3 has no minimum of sessions; S4 counts steps that ended early as well and names them.
- `data_flow.edges[].source.id` goes out as recorded: one value in all subscription recordings, it names the tool.
- R2 in a later full request: the spelling of the recorded request at the same place.

## Findings
- F-080 — Fed with the recorded answers and ids, the session builder gives back every recorded request byte for byte
- F-081 — Session replay, acceptance: 56 of 56 requests accepted, whatever their kind; tokens spent
- F-082 — The first request of a session counts the recorded input total, although session id and prompt id are new
- F-083 — A later request's input total differs from the recorded one by exactly the difference in output tokens of the answers before it
- F-084 — Session outcomes: category A follows the script in 15 of 15 steps; with the key, no category C session runs through without a further tool call
- F-085 to F-090 — final answers; own thinking echoed; `continue` with own ids; age; the adapted session; SK

## Open questions
1. C does not meet the gate as worded: 0 of 3 sessions ran through. All five divergences are one more `Bash` call where the recording ended the step; 0 of 17 followed calls had the recorded input. Keep the condition, allow more sessions (19 requests of this budget are unused), or reword it?
2. Does a step that ended early count as "without diverging" (C4, session 3)?
3. F-083 is exact in 44 of 44: should S2 judge later requests by it?

## Category gate, `dev` item
- **A: met** — key recording, `verify` 17 rows PASS, three sessions, S1 and S2 PASS in all three, 3 of 3 sessions through every step, SK PASS.
- **C: not met** — key recording, `verify` 27 rows PASS, three sessions, S1 and S2 PASS in all three, SK PASS: met; one of three sessions through every step without diverging: not met (0 of 3).
