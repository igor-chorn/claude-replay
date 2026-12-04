# Tables for report 016

Claude Code 2.1.333, profile clean, API key; replayed 2026-12-04. Counts, sizes and names only. Runs:
**A** = `20261202T120214Z-A1-A5` (haiku), **C** = `20261203T110919Z-C1-C5` (haiku), **C4** =
`20261203T110857Z-C4` (haiku), **Cs** = `20261202T133149Z-C1-C5` (haiku, subscription, adapted),
**As** = `20261202T120357Z-A1-A5` (sonnet), **Cn** = `20261204T105446Z-C1-C5` (sonnet, recorded in this
task). Sessions of A, C, C4 and Cs are those of task 015, judged again; nothing was sent to them.

## 1. What was sent, against the budget

| Part | Run | What | Requests | Allowed | Status 200, complete | Rejected |
|---|---|---|---|---|---|---|
| B | As | one session, `--autonomous` | 5 | 5 | 5 | 0 |
| C | Cn | one recording, `confirm` | 1 recording | 1 (+1 repeat) | 10 of 10 in the recording | — |
| C | Cn | sessions | 0 | 20 | — | not sent: `verify` has 3 FAIL |
| D.1 | C | `--verbatim --all`, one attempt | 10 | 10 | 5 (`create`) | 5 (`continue`, 404) |
| D.2 | Cn | `--verbatim --all` | 0 | 10 | — | not sent: `verify` has 3 FAIL |
| | all | | 15 | 47 | 10 | 5; repeats for 429/529: 0 of 2 |

## 2. Outcome of every step in every session

| Run | Session | Requests | Step 1 | Step 2 | Step 3 | Step 4 | Step 5 | Session |
|---|---|---|---|---|---|---|---|---|
| A | 1, 2, 3 | 5 each | follows | follows | follows | follows | follows | completed |
| C | 1 | 2 | diverged | not reached | not reached | not reached | not reached | diverged |
| C | 2 | 6 | follows | follows | diverged | not reached | not reached | diverged |
| C | 3 | 10 | follows | follows | follows | follows | diverged | diverged |
| C4 | 1, 2 | 4 each | diverged | | | | | diverged |
| C4 | 3 | 3 | ended early | | | | | completed |
| Cs | 1 | 10 | follows | follows | follows | follows | follows | completed |
| As | 1 | 5 | follows | follows | follows | follows | follows | completed |
| Cn | none | 0 | | | | | | not sent |

## 3. Rows S and SC of `compare_replay`

| Run | Session rows | S1 | S2 | S3 | S4 | SC | SK |
|---|---|---|---|---|---|---|---|
| A | 18 | PASS ×3 | PASS ×3 | PASS ×5 | PASS ×5 | PASS | PASS |
| C | 18 | PASS ×3 | PASS ×3 | steps 1, 2, 4 PASS; steps 3, 5 FAIL | SKIP ×5 | PASS | PASS |
| C4 | 9 | PASS ×3 | PASS ×3 | FAIL (0 of 3 follow) | SKIP | PASS | not asked |
| Cs | 13 (`a` rows) | PASS | PASS | PASS ×5 | SKIP ×5 | PASS | not asked |
| As | 13 | PASS | PASS | PASS ×5 | SKIP ×5 | PASS | not asked |

S2, requests judged per session, all as predicted: A 5, 5, 5; C 2, 6, 10; C4 4, 4, 3; Cs 10; As 5 — 59 of
59. No request was left unjudged (no session went on after a step that ended early).

SC, places of the script sent per session, of all places: A 5, 5, 5 of 5; C 2, 6, 10 of 10; C4 4, 4, 3
of 4; Cs 10 of 10; As 5 of 5. Places sent in no session: none in any run.

## 4. The session on sonnet (run As): input totals

| Request | Recorded total | Own output before | Recorded output before | Predicted | Found |
|---|---|---|---|---|---|
| 1 | 16,594 | 0 | 0 | 16,594 | 16,594 |
| 2 | 16,627 | 13 | 13 | 16,627 | 16,627 |
| 3 | 17,495 | 909 | 857 | 17,547 | 17,547 |
| 4 | 17,645 | 1,047 | 992 | 17,700 | 17,700 |
| 5 | 17,824 | 1,234 | 1,159 | 17,899 | 17,899 |

First request, input / cache creation / cache read: 2 / 4,630 / 11,962 recorded and replayed. Bodies sent:
48,045, 48,267, 50,464, 51,018, 51,971 bytes (recorded 48,045, 48,267, 50,364, 50,885, 51,757). Thinking
blocks in the session's answers: 0 of 5 (recorded: 1, in the last answer). Recording 46 h 48 min old.

Where an answer before the request had a thinking block, on haiku: 37 of 44 later requests; the rule
holds in 37 of 37.

## 5. The recording on sonnet (run Cn) against the one on haiku (run C)

| | Cn (sonnet) | C (haiku) |
|---|---|---|
| inference requests, per step | 10, two in every step | 10, two in every step |
| `continue` requests | 5 | 5 |
| tools called | `Bash` ×5, one per step | `Bash` ×5, one per step |
| tools offered / `anthropic-beta` values | 15 / 16 | 15 / 16 |
| `create` body, bytes | 55,111–61,325 | 55,063–65,835 |
| `continue` body, bytes | 1,084–2,560 | 1,128–1,512 |
| answers with a thinking block | 0 of 10 | 4 of 10 |
| system-role messages in the conversation | 3 | 10 |
| last message of a request | system-role (records 1–3), then `user` | system-role, always |
| block that carries the cache marker | system-role text (1–3), prompt text (5, 7, 9), `tool_result` (4, 6, 8, 10) | system-role text, always |
| `messages` of a `continue` request | 2 entries (record 2), 1 entry (4, 6, 8, 10) | 2 entries |
| input total, first–last request | 19,084–21,492 | 18,997–21,797 |
| output tokens, sum | 1,429 | 2,233 |
| cost by the CLI's count, USD | 0.1936 | 0.0137 |
| `verify` rows | 27: 24 PASS, 3 FAIL | 27: 27 PASS |

## 6. `verify` on run Cn

| Rows | Result | Rules applied |
|---|---|---|
| P1, P2.1–5, T1, T3.1–5, T4.1–5 | PASS | — |
| T2.0 | PASS | R0 ×1 |
| T2.1, 2.3, 2.5, 2.7, 2.9 (`create` → `continue`) | PASS | R3 ×1, R4 ×1, R6 ×4 |
| T2.2 (`continue` → `create`, steps 1 → 2) | PASS | R2 ×2, R3 ×1, R4 ×1 |
| T2.4, T2.6, T2.8 (`continue` → `create`, steps 2 → 3, 3 → 4, 4 → 5) | FAIL | R2 ×1, R3 ×1, R4 ×1, and one difference no rule covers |

The uncovered difference, one per failing row: `messages[9]`, `messages[13]`, `messages[17]`
`.content[0].cache_control: removed` — a `tool_result` block that the `continue` request had sent with the
cache marker stands in the next step's history without it.

## 7. Verbatim replay of run C, 23 h 46 min after the recording

| Record | Kind | Recorded material carried: assistant messages / thinking signatures / server-made ids | Status | Input total, replay / recorded | Decision | Tool input identical |
|---|---|---|---|---|---|---|
| 1 | `create` | 0 / 0 / 0 | 200 | 18,997 / 18,997 | `Bash`, as recorded | no |
| 2 | `continue` | 0 / 0 / 3 | 404 `not_found_error` | — | — | — |
| 3 | `create` | 2 / 1 / 3 | 200 | 19,860 / 19,860 | `Bash`, as recorded | no |
| 4 | `continue` | 0 / 0 / 3 | 404 `not_found_error` | — | — | — |
| 5 | `create` | 4 / 2 / 4 | 200 | 20,617 / 20,617 | `Bash`, as recorded | no |
| 6 | `continue` | 0 / 0 / 3 | 404 `not_found_error` | — | — | — |
| 7 | `create` | 6 / 3 / 5 | 200 | 20,986 / 20,986 | `Bash`, as recorded | no |
| 8 | `continue` | 0 / 0 / 3 | 404 `not_found_error` | — | — | — |
| 9 | `create` | 8 / 4 / 6 | 200 | 21,464 / 21,464 | `Bash`, as recorded | yes |
| 10 | `continue` | 0 / 0 / 3 | 404 `not_found_error` | — | — | — |

Error message of the five rejections, verbatim: "No thread state was found for the requested
`previous_message_id`. Replay the full conversation with `thread: {"type": "create"}` to start a new
Thread." Each `continue` record names a message of the recorded session.

Rows: D1 PASS ×5 and D2 PASS ×5 for the `create` records of this batch (no
`anthropic-thinking-prefix-mismatch` header); D3.1 FAIL (two attempts of record 1 by now, both with another
input), D3 SKIP ×4, D4 SKIP ×5; D1c FAIL ×5, D2c SKIP ×5, D3c SKIP ×5. Counted apart: strict 22 rows, 1
FAIL; continue 15 rows, 5 FAIL.

Cache of the accepted requests, creation / read: 5,471 / 13,524; 863 / 18,995; 757 / 19,858; 369 / 20,615;
478 / 20,984 (recorded: 5,471 / 13,524; 378 / 19,480; 450 / 20,165; 137 / 20,847; 153 / 21,309).

## 8. Tokens

| What | Model | Requests with usage | Input | Cache creation | Cache read | Output |
|---|---|---|---|---|---|---|
| session on As | sonnet | 5 | 18 | 9,360 | 76,989 | 2,962 |
| verbatim on C | haiku | 5 | 10 | 7,938 | 93,976 | 1,095 |
| recording Cn | sonnet | 10 | 26 | 7,966 | 197,948 | 1,429 |

## 9. Category gate

| Condition | A | C |
|---|---|---|
| **1. `dev` run** | `A1-A5`, haiku | `C1-C5`, haiku |
| a recording with the API key | met | met |
| `verify` all PASS | met (17 rows) | met (27 rows) |
| replayed three times as a session | met | met |
| S1 PASS in all three | met | met |
| S2 PASS in all three (every request judged) | met (15 requests) | met (18 requests) |
| SC PASS | met (5 of 5 places) | met (10 of 10 places) |
| SK PASS | met | met |
| item 1 | **met** | **met** |
| **2. `confirm` run** | `A1-A5`, sonnet | `C1-C5`, sonnet |
| a recording with the API key | met | met |
| `verify` all PASS | met (17 rows) | **not met** (24 of 27; T2.4, T2.6, T2.8 FAIL) |
| replayed as a session, once or twice | met (once) | **not met** (not sent) |
| S1 PASS | met | **not met** (no session) |
| S2 PASS | met (5 requests) | **not met** (no session) |
| SC, reported | PASS, 5 of 5 places | — |
| item 2 | **met** | **not met** |
| **the gate** | **met** | **not met** |

Reported, not deciding: S3 PASS in 5 of 5 steps for A on both models, S4 PASS ×5 on haiku and SKIP on
sonnet (one session); for C on haiku S3 PASS in steps 1, 2, 4 and FAIL in steps 3, 5, S4 SKIP.
