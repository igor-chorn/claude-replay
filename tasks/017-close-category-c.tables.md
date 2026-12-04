# Tables for report 017

Claude Code 2.1.333, profile clean, API key; 2026-12-04. Counts, sizes and names only. Runs: **Cn** =
`20261204T105446Z-C1-C5` (sonnet, recorded in task 016), **C4n** = `20261204T113912Z-C4` (haiku, recorded
in this task), **C** = `20261203T110919Z-C1-C5` (haiku, task 014).

## 1. What was sent, against the budget

| Part | Run | What | Requests | Allowed | Status 200, complete | Rejected |
|---|---|---|---|---|---|---|
| B | Cn | one session, `--autonomous` | 10 | 20 | 10 | 0 |
| C.1 | Cn | `--verbatim --all` | 10 | 10 | 5 (`create`) | 5 (`continue`, 404) |
| C.2 | C4n | one recording, `dev` | 1 recording | 1 (+1 repeat) | 4 of 4 in the recording | — |
| C.2 | C4n | `--verbatim --all`, at once | 4 | 13 with C.3 | 1 (`create`) | 3 (`continue`, 400) |
| C.3 | C4n | `--verbatim --record K`, K = 2, 3, 4 | 3 | | 0 | 3 (`continue`, 404) |
| | all | | 27 | 45 | 16 | 11; repeats for 429/529: 0 of 2 |

`--force` was not used. A second session on Cn was not needed: the first reached every place.

## 2. Part A: `verify` and the builder on every recording

| Recordings | `verify` rows | Result | R1 counted | Builder: recorded requests rebuilt byte for byte |
|---|---|---|---|---|
| 20 earlier ones (A ×11, C ×8, manual) | 5–27 each, as before | all PASS; rows and rule counts unchanged (T1 names the new index) | nowhere | 75 of 75 |
| Cn | 27 | all PASS (24 PASS, 3 FAIL before) | T2.4, T2.6, T2.8: `R1 x1` each | 10 of 10 |
| C4n (new) | 9 | all PASS | nowhere | 4 of 4, checked after the table above was made: 89 of 89 with it |

Rule counts of the three pairs that failed before: `R1 x1, R2 x1, R3 x1, R4 x1`.

`compare_replay` on the seven runs that had replays: no row id added or removed; one status changed,
`D3.1` of run C from FAIL to PASS (two attempts, the recorded tool in both, the recorded input in
neither); no forced row.

## 3. Part B: the session on Cn, step by step

| Step | Requests | Recorded decision | Replay decision | Outcome | Tool input identical |
|---|---|---|---|---|---|
| 1 | `create`, `continue` | `Bash`, text | `Bash`, text | follows | yes |
| 2 | `create`, `continue` | `Bash`, text | `Bash`, text | follows | yes |
| 3 | `create`, `continue` | `Bash`, text | `Bash`, text | follows | yes |
| 4 | `create`, `continue` | `Bash`, text | `Bash`, text | follows | no (similarity 0.81) |
| 5 | `create`, `continue` | `Bash`, text | `Bash`, text | follows | no (similarity 0.83) |

Session: completed, 10 of 10 requests status 200 with a complete stream, recording 43 min old.

| Row | Status | Numbers |
|---|---|---|
| S1.1 | PASS | 10 requests (5 `create`, 5 `continue`) |
| S2.1 | PASS | 10 requests judged, 10 as predicted |
| S3.1–S3.5 | PASS ×5 | 1 of 1 session follows in each step; inputs identical 3 of 5 |
| S4.1–S4.5 | SKIP ×5 | one session, three needed |
| SC | PASS | 10 of 10 places |

S2, per request: recorded total / own output before / recorded output before / predicted = found.

| Request | Kind | Recorded | Own output | Recorded output | Predicted and found |
|---|---|---|---|---|---|
| 1 | `create` | 19,084 | 0 | 0 | 19,084 |
| 2 | `continue` | 19,746 | 129 | 129 | 19,746 |
| 3 | `create` | 20,131 | 399 | 355 | 20,175 |
| 4 | `continue` | 20,406 | 512 | 468 | 20,450 |
| 5 | `create` | 20,743 | 832 | 774 | 20,801 |
| 6 | `continue` | 20,905 | 945 | 887 | 20,963 |
| 7 | `create` | 20,978 | 996 | 934 | 21,040 |
| 8 | `continue` | 21,188 | 1,107 | 1,042 | 21,253 |
| 9 | `create` | 21,267 | 1,172 | 1,105 | 21,334 |
| 10 | `continue` | 21,492 | 1,264 | 1,213 | 21,543 |

## 4. Part C: verbatim replay, every attempt

| Run | Record | Kind | Age at sending | Status | Error type | Input total, replay / recorded |
|---|---|---|---|---|---|---|
| C4n | 1 | `create` | 10 s | 200 | — | 18,993 / 18,993 |
| C4n | 2 | `continue` | 10 s | 400 | `invalid_request_error` | — |
| C4n | 3 | `continue` | 9 s | 400 | `invalid_request_error` | — |
| C4n | 4 | `continue` | 7 s | 400 | `invalid_request_error` | — |
| C4n | 2 | `continue` | 10 min 43 s | 404 | `not_found_error` | — |
| C4n | 3 | `continue` | 10 min 43 s | 404 | `not_found_error` | — |
| C4n | 4 | `continue` | 10 min 40 s | 404 | `not_found_error` | — |
| Cn | 1 | `create` | 43 min 55 s | 200 | — | 19,084 / 19,084 |
| Cn | 2 | `continue` | 43 min 55 s | 404 | `not_found_error` | — |
| Cn | 3 | `create` | 43 min 50 s | 200 | — | 20,131 / 20,131 |
| Cn | 4 | `continue` | 43 min 50 s | 404 | `not_found_error` | — |
| Cn | 5 | `create` | 43 min 45 s | 200 | — | 20,743 / 20,743 |
| Cn | 6 | `continue` | 43 min 45 s | 404 | `not_found_error` | — |
| Cn | 7 | `create` | 43 min 41 s | 200 | — | 20,978 / 20,978 |
| Cn | 8 | `continue` | 43 min 41 s | 404 | `not_found_error` | — |
| Cn | 9 | `create` | 43 min 38 s | 200 | — | 21,267 / 21,267 |
| Cn | 10 | `continue` | 43 min 38 s | 404 | `not_found_error` | — |

Error messages, verbatim. 400: "The requested `previous_message_id` has already been continued. Each
response `id` may be continued at most once; continue from the Thread's most recent response `id`." 404:
"No thread state was found for the requested `previous_message_id`. Replay the full conversation with
`thread: {"type": "create"}` to start a new Thread."

`continue` records by age, with task 016: 7–10 s 400 (3 of 3); 10 min 40 s 404 (3 of 3); 43 min 404 (5 of
5); 23 h 46 min 404 (5 of 5). Accepted: 0 of 16.

The accepted `create` records: `Bash` as recorded in 6 of 6; input identical in 3 of 5 on Cn (records 1,
3, 9) and 0 of 1 on C4n; no `anthropic-thinking-prefix-mismatch` header.

Rows: Cn — D1 PASS ×5, D2 PASS ×5, D3 SKIP ×5, D4 SKIP ×5 (strict 20 rows, 0 FAIL); D1c FAIL ×5, D2c
SKIP ×5, D3c SKIP ×5 (continue 15 rows, 5 FAIL). C4n — D1, D2 PASS, D3, D4 SKIP (strict 4 rows, 0 FAIL);
D1c FAIL ×6, D2c SKIP ×6, D3c SKIP ×3 (continue 15 rows, 6 FAIL).

## 5. Tokens

| What | Model | Requests with usage | Input | Cache creation | Cache read | Output |
|---|---|---|---|---|---|---|
| session on Cn | sonnet | 10 | 26 | 8,017 | 198,346 | 1,531 |
| verbatim on Cn | sonnet | 5 | 16 | 1,519 | 100,668 | 573 |
| verbatim on C4n | haiku | 1 | 2 | 0 | 18,991 | 315 |
| recording C4n | haiku | 4 | 8 | 7,438 | 72,500 | 1,375 |

Cost of the recording C4n by the CLI's count: 0.0023 USD.

## 6. Category gate for C

| Condition | Status |
|---|---|
| **1. `dev` run** — `C1-C5`, haiku (run C) | |
| a recording with the API key | met |
| `verify` all PASS | met (27 rows, again on the new extract) |
| replayed three times as a session | met |
| S1 PASS in all three | met |
| S2 PASS in all three | met (18 requests judged) |
| SC PASS | met (10 of 10 places) |
| SK PASS | met |
| item 1 | **met** |
| **2. `confirm` run** — `C1-C5`, sonnet (run Cn) | |
| a recording with the API key | met |
| `verify` all PASS | met (27 rows, with R1 in three pairs) |
| replayed as a session, once or twice | met (once) |
| S1 PASS | met (10 requests) |
| S2 PASS | met (10 requests judged) |
| SC, reported | PASS, 10 of 10 places |
| item 2 | **met** |
| **the gate** | **met** |

Nothing in this table was made with `--force`. Reported, not deciding: S3 PASS in 5 of 5 steps on sonnet,
S4 SKIP; on haiku S3 PASS in steps 1, 2, 4 and FAIL in steps 3, 5, S4 SKIP.
