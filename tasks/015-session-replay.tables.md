# Tables for report 015

Claude Code 2.1.333 recordings, model `claude-haiku-5-5` (`dev`), profile clean; replayed 2026-12-03 with
the API key. Counts, sizes and names only. Runs: **A** = `20261202T120214Z-A1-A5` (key), **C** =
`20261203T110919Z-C1-C5` (key), **C4** = `20261203T110857Z-C4` (key), **Cs** = `20261202T133149Z-C1-C5`
(subscription, adapted).

## 1. Requests sent, against the budget

| Item | Run | Sessions | Requests | Allowed | Status 200, complete |
|---|---|---|---|---|---|
| 1 | A | 3 and 1 damaged | 15 + 1 | 16 | 16 of 16 |
| 2 | C | 3 and 1 damaged | 18 + 1 | 31 | 19 of 19 |
| 3 | C4 | 3 | 11 | 15 | 11 of 11 |
| 5 | Cs | 1 | 10 | 10 | 10 of 10 |
| | all | 12 | 56 | 75 | 56 of 56; repeats for 429/529: 0 of 3 |

By kind: 12 first `create` (2 damaged), 22 later `create`, 22 `continue`. Tokens over the 56 requests:
input 112, cache creation 61,473, cache read 1,052,119, output 17,520.

## 2. Outcome of every step in every session

| Run | Session | Requests | Step 1 | Step 2 | Step 3 | Step 4 | Step 5 | Session |
|---|---|---|---|---|---|---|---|---|
| A | 1 | 5 | follows | follows | follows | follows | follows | completed |
| A | 2 | 5 | follows | follows | follows | follows | follows | completed |
| A | 3 | 5 | follows | follows | follows | follows | follows | completed |
| C | 1 | 2 | diverged | not reached | not reached | not reached | not reached | diverged |
| C | 2 | 6 | follows | follows | diverged | not reached | not reached | diverged |
| C | 3 | 10 | follows | follows | follows | follows | diverged | diverged |
| C4 | 1 | 4 | diverged | | | | | diverged |
| C4 | 2 | 4 | diverged | | | | | diverged |
| C4 | 3 | 3 | ended early | | | | | completed |
| Cs | 1 | 10 | follows | follows | follows | follows | follows | completed |

## 3. Where a session left the script

| Run | Session | At record | Kind of request | Recorded answer | Replay answer | Kind |
|---|---|---|---|---|---|---|
| C | 1 | 2 (step 1) | `continue` | text | `Bash` | a call where the recording ended |
| C | 2 | 6 (step 3) | `continue` | text | `Bash` | a call where the recording ended |
| C | 3 | 10 (step 5) | `continue` | text | `Bash` | a call where the recording ended |
| C4 | 1 | 4 | `continue` | text | `Bash` | a call where the recording ended |
| C4 | 2 | 4 | `continue` | text | `Bash` | a call where the recording ended |
| C4 | 3 | 3 | `continue` | `Bash` | text | ended early |

No other tool name and no other number of calls in any response.

| Run | Tool calls that followed the script | Input identical | `command` identical | Command similarity, lowest–highest |
|---|---|---|---|---|
| C | 9 | 0 | 1 | 0.53–1.00 |
| C4 | 8 | 0 | 0 | 0.05–0.98 |
| Cs | 5 | 1 | 1 | 0.46–1.00 |

## 4. Rows of `compare_replay`

| Run | Rows | S1 | S2 | S3 | S4 | SK |
|---|---|---|---|---|---|---|
| A | 17 | PASS ×3 | PASS ×3 | PASS ×5 | PASS ×5 | PASS |
| C | 17 | PASS ×3 | PASS ×3 | steps 1, 2, 4 PASS; steps 3, 5 FAIL | SKIP ×5 | PASS |
| C4 | 8 | PASS ×3 | PASS ×3 | step 1 FAIL (0 of 3 follow) | SKIP | not asked |
| Cs | 12 (`a` rows) | PASS | PASS | PASS ×5 | SKIP ×5 | not asked |

S3, sessions that follow of those that reached the step: A 3/3 in every step; C 2/3, 2/2, 1/2, 1/1, 0/1;
C4 0/3; Cs 1/1 in every step. The record-by-record rows stored earlier still read: A 42, C 4, all PASS.

## 5. First request: input / cache creation / cache read (S2)

| Run | Recorded | Session 1 | Session 2 | Session 3 | Total, all |
|---|---|---|---|---|---|
| A | 2/6,363/11,962 | 2/6,363/11,962 | 2/0/18,325 | 2/0/18,325 | 18,327 |
| C | 2/5,471/13,524 | 2/5,471/13,524 | 2/0/18,995 | 2/0/18,995 | 18,997 |
| C4 | 2/6,417/13,524 | 2/6,417/13,524 | 2/0/19,941 | 2/0/19,941 | 19,943 |
| Cs | 2/4,808/12,979 | 2/6,781/11,006 | | | 17,789 |

The body of every first request has the recorded length.

## 6. Later requests: replay total minus recorded total

The difference equals the difference in output tokens of the answers before the request in 44 of 44.

| Run | Session | Per record, in order |
|---|---|---|
| A | 1 | r2 +17, r3 −41, r4 −36, r5 −19 |
| A | 2 | r2 +5, r3 +73, r4 +85, r5 +113 |
| A | 3 | r2 +23, r3 +103, r4 +93, r5 +81 |
| C | 1 | r2 −93 |
| C | 2 | r2 +2, r3 −3, r4 −6, r5 −26, r6 +20 |
| C | 3 | r2 −3, r3 +15, r4 +11, r5 −22, r6 −107, r7 −160, r8 −187, r9 −205, r10 −210 |
| C4 | 1 | r2 −89, r3 −88, r4 +39 |
| C4 | 2 | r2 −158, r3 −61, r4 −77 |
| C4 | 3 | r2 −82, r3 −87 |
| Cs | 1 | r2 −84, r3 +75, r4 +75, r5 +105, r6 +99, r7 +108, r8 +85, r9 +74, r10 +12 |

Recorded totals, for scale: A 18,327–20,149; C 18,997–21,797; C4 19,943–22,528; Cs 17,789–20,456.

## 7. Final answers (S4), category A

| Step | Recorded characters | Replays | Median similarity recording–replay | Lowest replay–replay | Row |
|---|---|---|---|---|---|
| 1 | 132 | 200, 152, 208 | 0.515 | 0.524 | PASS |
| 2 | 1,761 | 1,670, 1,876, 1,907 | 0.648 | 0.549 | PASS |
| 3 | 372 | 386, 423, 298 | 0.467 | 0.296 | PASS |
| 4 | 392 | 462, 500, 344 | 0.294 | 0.232 | PASS |
| 5 | 3,056 | 2,271, 3,057, 3,592 | 0.410 | 0.365 | PASS |

## 8. SK: the damaged first request

| Run | Status | Body bytes, damaged / recorded | Input total, damaged / recorded | Prefix-mismatch header | Row |
|---|---|---|---|---|---|
| A | 200 | 47,631 / 53,905 | 16,124 / 18,327 | absent | PASS |
| C | 200 | 50,177 / 55,063 | 17,247 / 18,997 | absent | PASS |

## 9. Thinking, threads, age

| Run | Later `create` requests echoing an own thinking block | `continue` requests accepted | Age of the recording |
|---|---|---|---|
| A | 9 of 12 | none in the run | 25 h 13 min |
| C | 6 of 6 | 9 of 9 | 2 h 08 min |
| C4 | no later `create` | 8 of 8 | 2 h 09 min |
| Cs | 4 of 4 | 5 of 5 | 23 h 46 min |

No response of the 56 carries `anthropic-thinking-prefix-mismatch`.

## 10. The `dev` item of the category gate

| Condition | A (`A1-A5`) | C (`C1-C5`) |
|---|---|---|
| a recording with the API key | met | met |
| `verify` all PASS | met (17 rows) | met (27 rows) |
| replayed three times as a session | met | met |
| S1 PASS in all three | met | met |
| S2 PASS in all three | met | met |
| one of the three runs through every step without diverging | met (3 of 3) | **not met** (0 of 3: diverged in step 1, 3 and 5) |
| SK PASS | met | met |
| the item | **met** | **not met** |

Reported, not deciding: S3 PASS 5 of 5 steps and S4 PASS 5 of 5 steps for A; for C, S3 PASS in steps 1, 2, 4
and FAIL in steps 3, 5, S4 SKIP. The single case `C4`: S1 and S2 PASS in all three sessions; two sessions
diverged, one ended early without diverging.
