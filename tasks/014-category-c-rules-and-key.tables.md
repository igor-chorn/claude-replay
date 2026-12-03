# Tables for report 014

Claude Code 2.1.333, model `claude-haiku-5-5` (`dev`), profile clean. Counts, sizes and names only.

## 1. `verify` on the two key recordings (Part B)

| Recording | Rows | Row ids | Result |
|---|---|---|---|
| `20261203T110857Z-C4` | 9 | P1, P2.1, T1, T2.0, T2.1–T2.3, T3.1, T4.1 | all PASS |
| `20261203T110919Z-C1-C5` | 27 | P1, P2.1–P2.5, T1, T2.0, T2.1–T2.9, T3.1–T3.5, T4.1–T4.5 | all PASS |

`extract` exit 0 and `inventory` exit 0 with 0 problems on both; auth asked key, seen `api_key`;
model asked and seen `claude-haiku-5-5` in every request and response.

## 2. `verify` on the recordings that existed before (Part A)

| Recordings | Rows per recording | Result | Rule counts per pair against before |
|---|---|---|---|
| category C, subscription: C1, C2, C3, C5 | 7 | all PASS (6 rows and 1 FAIL each before) | new |
| category C, subscription: C4 | 10 | all PASS (9 rows, 4 FAIL before) | new |
| category C, subscription: C1-C5 | 27 | all PASS (22 rows, 9 FAIL before) | new |
| category A: three A1, two A1-A2, six A1-A5 | 5, 8, 17 | all PASS, same rows as before | identical in 26 of 26 pairs |
| `manual` | 5 | all PASS | no pair |

## 3. Rules per pair

| Pair | Checked by | Subscription | Key |
|---|---|---|---|
| any → `continue` | R6 | R3 x1, R4 x1, R5 x1, R6 x5 | R3 x1, R4 x1, R6 x4 |
| `continue` → `create` | R7 | R2 x2, R3 x1, R4 x1, R5 x1, R7 x1 | R2 x2, R3 x1, R4 x1 |
| `create` → `create` (category A) | R7 | as before: R2, R3, R4, R5 | as before: R2, R3, R4 |

R6 counts the parts of the request it accounts for: `thread`, `messages`, `system`, `tools`, and
`data_flow.edges` where the chain has `data_flow`. R7 counts `data_flow.edges` when it grew.

## 4. T4: tool results equal to the CLI's `user` events

| Recording | Auth | Equal |
|---|---|---|
| C1, C2, C3, C5 (task 013) | subscription | 1 of 1 each |
| C4 (task 013) | subscription | 5 of 5 |
| C1-C5 (task 013) | subscription | 5 of 5, one per step |
| C4 | key | 3 of 3 |
| C1-C5 | key | 5 of 5, one per step |

## 5. Requests of the key recordings

Usage is input / cache creation / cache read / output.

| Recording | Record | Step | Kind | Body bytes | Tools | Messages | Usage | Stop reason |
|---|---|---|---|---|---|---|---|---|
| C4 | 1 | 1 | create | 58,143 | 15 | 2 | 2/6,417/13,524/334 | tool_use |
| C4 | 2 | 1 | continue | 2,820 | absent | 2 | 2/1,088/19,941/205 | tool_use |
| C4 | 3 | 1 | continue | 1,586 | absent | 2 | 2/531/21,029/377 | tool_use |
| C4 | 4 | 1 | continue | 1,948 | absent | 2 | 2/966/21,560/400 | end_turn |
| C1-C5 | 1 | 1 | create | 55,063 | 15 | 2 | 2/5,471/13,524/241 | tool_use |
| C1-C5 | 2 | 1 | continue | 1,512 | absent | 2 | 2/485/18,995/339 | end_turn |
| C1-C5 | 3 | 2 | create | 57,925 | 15 | 8 | 2/378/19,480/121 | tool_use |
| C1-C5 | 4 | 2 | continue | 1,434 | absent | 2 | 2/307/19,858/396 | end_turn |
| C1-C5 | 5 | 3 | create | 60,738 | 15 | 14 | 2/450/20,165/201 | tool_use |
| C1-C5 | 6 | 3 | continue | 1,128 | absent | 2 | 2/232/20,615/88 | end_turn |
| C1-C5 | 7 | 4 | create | 63,106 | 15 | 20 | 2/137/20,847/260 | tool_use |
| C1-C5 | 8 | 4 | continue | 1,199 | absent | 2 | 2/325/20,984/114 | end_turn |
| C1-C5 | 9 | 5 | create | 65,835 | 15 | 26 | 2/153/21,309/171 | tool_use |
| C1-C5 | 10 | 5 | continue | 1,423 | absent | 2 | 2/333/21,462/302 | end_turn |

## 6. Key against subscription, category C

| | Subscription (task 013) | Key (this task) |
|---|---|---|
| `continue` requests after a tool call | yes, 13 of 23 requests | yes, 8 of 14 requests |
| top-level keys, `create` / `continue` | 13 / 12 | 12 / 11 (no `data_flow`) |
| `anthropic-beta` values | 18 | 16 (`oauth-2025-04-20`, `extended-cache-ttl-2025-04-11` absent) |
| cache marker | `ephemeral`, `ttl: 1h` | `ephemeral`, no `ttl` |
| tools offered | 14 | 15 (`Workflow` added) |
| requests per step, scenario | 2, 2, 2, 2, 2 | 2, 2, 2, 2, 2 |
| requests and tool calls, C4 alone | 5 and 5 | 4 and 3 |
| tools called | `Bash` only | `Bash` only |
| cache read of the first request | 12,979 | 13,524 |
| cost by the CLI's count, C4 / scenario | 0.0053 / 0.0151 USD | 0.0025 / 0.0137 USD |

## 7. The one replay (Part C)

Record 1 of `20261203T110919Z-C1-C5`, strict, 58 s after the original.

| | Original | Replay |
|---|---|---|
| status | 200 | 200 |
| input tokens | 2 | 2 |
| cache creation | 5,471 | 0 |
| cache read | 13,524 | 18,995 |
| total input | 18,997 | 18,997 |
| output tokens | 241 | 241 |
| stop reason, blocks | tool_use, one `tool_use` | tool_use, one `tool_use` |
| tool called | `Bash` | `Bash` |
| input | `command` 259 characters, `description` 47 | `command` 253 characters (differs), `description` 47 (equal) |

| Row | Result |
|---|---|
| D1.1.1 | PASS |
| D2.1.1 | PASS |
| D3.1 | SKIP (1 complete attempt, 2 needed) |
| D4.1 | SKIP (no attempt with a text answer) |

Same tool (name): yes. Same input: no.
