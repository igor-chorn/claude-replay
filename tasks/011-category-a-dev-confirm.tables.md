# Tables for report 011

Structure only: row ids, results, counts. Input-side numbers are input / cache creation / cache read tokens.

## Part 1 — adapted-replay probe: `dev`, subscription recording

Run `20261202T120037Z-A1-A5`. `inventory`, first lines:

```
auth: subscription (from the traffic: oauth x5); asked: subscription
model asked: claude-haiku-5-5 (dev)
model seen: requests claude-haiku-5-5 x5; responses claude-haiku-5-5 x5
```

| `verify` row | Result | Numbers |
|---|---|---|
| P1 | PASS | 39 flows, 6 classes, no unknown, no TLS failure, 4 response-less (telemetry) |
| P2.1 | PASS | 1 message id(s) match both ways; usage equal in 4 fields |
| P2.2 | PASS | 1 message id(s) match both ways; usage equal in 4 fields |
| P2.3 | PASS | 1 message id(s) match both ways; usage equal in 4 fields |
| P2.4 | PASS | 1 message id(s) match both ways; usage equal in 4 fields |
| P2.5 | PASS | 1 message id(s) match both ways; usage equal in 4 fields |
| T1 | PASS | 5 inference flow(s); index and files match the dump |
| T2.0 | PASS | R0 x1; `data_flow` list empty |
| T2.1 | PASS | prefix of 3 messages; new tail user[(string content) x1], system[text x1]; rules R2 x1, R3 x1, R4 x1, R5 x1 |
| T2.2 | PASS | prefix of 6 messages; new tail user[(string content) x1], system[text x1]; rules R2 x1, R3 x1, R4 x1, R5 x1 |
| T2.3 | PASS | prefix of 9 messages; new tail user[(string content) x1], system[text x1]; rules R2 x1, R3 x1, R4 x1, R5 x1 |
| T2.4 | PASS | prefix of 12 messages; new tail user[(string content) x1], system[text x1]; rules R2 x1, R3 x1, R4 x1, R5 x1 |
| T3.1 | PASS | assembled text equals the CLI result, 193 characters |
| T3.2 | PASS | assembled text equals the CLI result, 1745 characters |
| T3.3 | PASS | assembled text equals the CLI result, 407 characters |
| T3.4 | PASS | assembled text equals the CLI result, 417 characters |
| T3.5 | PASS | assembled text equals the CLI result, 2984 characters |

`compare_replay`: strict 0 rows, 0 FAIL; adapted 22 rows, 1 FAIL.

| `compare_replay` row | Result | Numbers |
|---|---|---|
| D1a.1.1 | PASS | HTTP 200, 20 events to `message_stop`, no mismatch header; age 48 s |
| D2a.1.1 | PASS | total 16249 in both; original 2/6803/9444, replay 2/6803/9444 |
| D1a.1.2 | PASS | HTTP 200, 19 events to `message_stop`, no mismatch header; age 70 s |
| D2a.1.2 | PASS | total 16249 in both; original 2/6803/9444, replay 2/0/16247 |
| D3a.1 | PASS | 2 of 2 decide as recorded (`end_turn`, text); thinking: original no, replays 1: no, 2: no |
| D4a.1 | **FAIL** | (a) median 0.462 vs half of lowest pair 0.500 (fails); tight: no; (b) length 193 in [73.5, 294] (holds) |
| D1a.2.1 | PASS | HTTP 200, 168 events to `message_stop`, no mismatch header; age 67 s |
| D2a.2.1 | PASS | total 16377 in both; original 2/4451/11924, replay 2/4451/11924 |
| D3a.2 | SKIP | 1 complete attempt(s), 2 needed |
| D4a.2 | SKIP | 1 attempt(s) with a text answer, 2 needed |
| D1a.3.1 | PASS | HTTP 200, 39 events to `message_stop`, no mismatch header; age 65 s |
| D2a.3.1 | PASS | total 17171 in both; original 2/819/16350, replay 2/819/16350 |
| D3a.3 | SKIP | 1 complete attempt(s), 2 needed |
| D4a.3 | SKIP | 1 attempt(s) with a text answer, 2 needed |
| D1a.4.1 | PASS | HTTP 200, 46 events to `message_stop`, no mismatch header; age 63 s |
| D2a.4.1 | PASS | total 17348 in both; original 2/202/17144, replay 2/202/17144 |
| D3a.4 | SKIP | 1 complete attempt(s), 2 needed |
| D4a.4 | SKIP | 1 attempt(s) with a text answer, 2 needed |
| D1a.5.1 | PASS | HTTP 200, 289 events to `message_stop`, no mismatch header; age 62 s |
| D2a.5.1 | PASS | total 17558 in both; original 2/235/17321, replay 2/235/17321 |
| D3a.5 | SKIP | 1 complete attempt(s), 2 needed |
| D4a.5 | SKIP | 1 attempt(s) with a text answer, 2 needed |

## Part 2 — `dev`, full matrix: key recording

Run `20261202T120214Z-A1-A5`. `inventory`, first lines:

```
auth: key (from the traffic: api_key x5); asked: key
model asked: claude-haiku-5-5 (dev)
model seen: requests claude-haiku-5-5 x5; responses claude-haiku-5-5 x5
```

| `verify` row | Result | Numbers |
|---|---|---|
| P1 | PASS | 54 flows, 5 classes, no unknown, no TLS failure, 6 response-less (telemetry) |
| P2.1 | PASS | 1 message id(s) match both ways; usage equal in 4 fields |
| P2.2 | PASS | 1 message id(s) match both ways; usage equal in 4 fields |
| P2.3 | PASS | 1 message id(s) match both ways; usage equal in 4 fields |
| P2.4 | PASS | 1 message id(s) match both ways; usage equal in 4 fields |
| P2.5 | PASS | 1 message id(s) match both ways; usage equal in 4 fields |
| T1 | PASS | 5 inference flow(s); index and files match the dump |
| T2.0 | PASS | R0 x1; no `data_flow` (R5 not applicable) |
| T2.1 | PASS | prefix of 3 messages; new tail user[(string content) x1], system[text x1]; rules R2 x1, R3 x1, R4 x1; R5 not applicable |
| T2.2 | PASS | prefix of 6 messages; new tail user[(string content) x1], system[text x1]; rules R2 x1, R3 x1, R4 x1; R5 not applicable |
| T2.3 | PASS | prefix of 9 messages; new tail user[(string content) x1], system[text x1]; rules R2 x1, R3 x1, R4 x1; R5 not applicable |
| T2.4 | PASS | prefix of 12 messages; new tail user[(string content) x1], system[text x1]; rules R2 x1, R3 x1, R4 x1; R5 not applicable |
| T3.1 | PASS | assembled text equals the CLI result, 132 characters |
| T3.2 | PASS | assembled text equals the CLI result, 1761 characters |
| T3.3 | PASS | assembled text equals the CLI result, 372 characters |
| T3.4 | PASS | assembled text equals the CLI result, 392 characters |
| T3.5 | PASS | assembled text equals the CLI result, 3056 characters |

`compare_replay`: strict 41 rows, 0 FAIL; adapted 0 rows, 0 FAIL.

| `compare_replay` row | Result | Numbers |
|---|---|---|
| D1.1.1 | PASS | HTTP 200, 19 events to `message_stop`, no mismatch header; age 37 s |
| D2.1.1 | PASS | total 18327 in both; original 2/6363/11962, replay 2/0/18325 |
| D1.1.2 | PASS | HTTP 200, 19 events to `message_stop`, no mismatch header; age 50 s |
| D2.1.2 | PASS | total 18327 in both; original 2/6363/11962, replay 2/0/18325 |
| D1.1.3 | PASS | HTTP 200, 18 events to `message_stop`, no mismatch header; age 62 s |
| D2.1.3 | PASS | total 18327 in both; original 2/6363/11962, replay 2/0/18325 |
| D3.1 | PASS | 3 of 3 decide as recorded (`end_turn`, text); thinking: original no, replays 1: no, 2: no, 3: no |
| D4.1 | PASS | (a) median 0.607 vs half of lowest pair 0.243 (holds); tight: yes; (b) length 132 in [68, 354] (holds) |
| D1.2.1 | PASS | HTTP 200, 163 events to `message_stop`, no mismatch header; age 35 s |
| D2.2.1 | PASS | total 18951 in both; original 2/4901/14048, replay 2/0/18949 |
| D1.2.2 | PASS | HTTP 200, 158 events to `message_stop`, no mismatch header; age 48 s |
| D2.2.2 | PASS | total 18951 in both; original 2/4901/14048, replay 2/0/18949 |
| D1.2.3 | PASS | HTTP 200, 157 events to `message_stop`, no mismatch header; age 61 s |
| D2.2.3 | PASS | total 18951 in both; original 2/4901/14048, replay 2/0/18949 |
| D3.2 | PASS | 3 of 3 decide as recorded (`end_turn`, text); thinking: original yes, replays 1: yes, 2: yes, 3: yes |
| D4.2 | PASS | (a) median 0.612 vs half of lowest pair 0.291 (holds); tight: yes; (b) length 1761 in [865, 3912] (holds) |
| D1.3.1 | PASS | HTTP 200, 33 events to `message_stop`, no mismatch header; age 33 s |
| D2.3.1 | PASS | total 19799 in both; original 2/848/18949, replay 2/0/19797 |
| D1.3.2 | PASS | HTTP 200, 32 events to `message_stop`, no mismatch header; age 47 s |
| D2.3.2 | PASS | total 19799 in both; original 2/848/18949, replay 2/0/19797 |
| D1.3.3 | PASS | HTTP 200, 29 events to `message_stop`, no mismatch header; age 59 s |
| D2.3.3 | PASS | total 19799 in both; original 2/848/18949, replay 2/0/19797 |
| D3.3 | PASS | 3 of 3 decide as recorded (`end_turn`, text); thinking: original no, replays 1: no, 2: no, 3: no |
| D4.3 | PASS | (a) median 0.759 vs half of lowest pair 0.246 (holds); tight: yes; (b) length 372 in [170.5, 728] (holds) |
| D1.4.1 | PASS | HTTP 200, 34 events to `message_stop`, no mismatch header; age 32 s |
| D2.4.1 | PASS | total 19959 in both; original 2/160/19797, replay 2/0/19957 |
| D1.4.2 | PASS | HTTP 200, 36 events to `message_stop`, no mismatch header; age 45 s |
| D2.4.2 | PASS | total 19959 in both; original 2/160/19797, replay 2/0/19957 |
| D1.4.3 | PASS | HTTP 200, 42 events to `message_stop`, no mismatch header; age 57 s |
| D2.4.3 | PASS | total 19959 in both; original 2/160/19797, replay 2/0/19957 |
| D3.4 | PASS | 3 of 3 decide as recorded (`end_turn`, text); thinking: original no, replays 1: no, 2: no, 3: no |
| D4.4 | PASS | (a) median 0.621 vs half of lowest pair 0.331 (holds); tight: no; (b) length 392 in [192.5, 834] (holds) |
| D1.5.1 | PASS | HTTP 200, 232 events to `message_stop`, no mismatch header; age 29 s |
| D2.5.1 | PASS | total 20149 in both; original 2/190/19957, replay 2/0/20147 |
| D1.5.2 | PASS | HTTP 200, 206 events to `message_stop`, no mismatch header; age 43 s |
| D2.5.2 | PASS | total 20149 in both; original 2/190/19957, replay 2/0/20147 |
| D1.5.3 | PASS | HTTP 200, 247 events to `message_stop`, no mismatch header; age 55 s |
| D2.5.3 | PASS | total 20149 in both; original 2/190/19957, replay 2/0/20147 |
| D3.5 | PASS | 3 of 3 decide as recorded (`end_turn`, text); thinking: original yes, replays 1: yes, 2: yes, 3: yes |
| D4.5 | PASS | (a) median 0.449 vs half of lowest pair 0.180 (holds); tight: yes; (b) length 3056 in [1209.5, 5626] (holds) |
| K.halve-system-message.5.4 | PASS | accepted; total 17921 against 20149; mismatch header present; age 70 s |

`--mutation drop-last-exchange` on record 5 gave no row: the tool refused ("the message immediately before
the last assistant message is not a user message") and sent nothing.

## Part 3 — `confirm`, short matrix: key recording

Run `20261202T120357Z-A1-A5`. `inventory`, first lines:

```
auth: key (from the traffic: api_key x5); asked: key
model asked: claude-sonnet-5-5 (confirm)
model seen: requests claude-sonnet-5-5 x5; responses claude-sonnet-5-5 x5
```

| `verify` row | Result | Numbers |
|---|---|---|
| P1 | PASS | 52 flows, 5 classes, no unknown, no TLS failure, 5 response-less (telemetry) |
| P2.1 | PASS | 1 message id(s) match both ways; usage equal in 4 fields |
| P2.2 | PASS | 1 message id(s) match both ways; usage equal in 4 fields |
| P2.3 | PASS | 1 message id(s) match both ways; usage equal in 4 fields |
| P2.4 | PASS | 1 message id(s) match both ways; usage equal in 4 fields |
| P2.5 | PASS | 1 message id(s) match both ways; usage equal in 4 fields |
| T1 | PASS | 5 inference flow(s); index and files match the dump |
| T2.0 | PASS | R0 x1; no `data_flow` (R5 not applicable) |
| T2.1 | PASS | prefix of 3 messages; new tail user[text x1]; rules R2 x1, R3 x1, R4 x1; R5 not applicable |
| T2.2 | PASS | prefix of 5 messages; new tail user[text x1]; rules R2 x1, R3 x1, R4 x1; R5 not applicable |
| T2.3 | PASS | prefix of 7 messages; new tail user[text x1]; rules R2 x1, R3 x1, R4 x1; R5 not applicable |
| T2.4 | PASS | prefix of 9 messages; new tail user[text x1]; rules R2 x1, R3 x1, R4 x1; R5 not applicable |
| T3.1 | PASS | assembled text equals the CLI result, 32 characters |
| T3.2 | PASS | assembled text equals the CLI result, 1891 characters |
| T3.3 | PASS | assembled text equals the CLI result, 390 characters |
| T3.4 | PASS | assembled text equals the CLI result, 422 characters |
| T3.5 | PASS | assembled text equals the CLI result, 4730 characters |

`compare_replay`: strict 20 rows, 0 FAIL; adapted 0 rows, 0 FAIL.

| `compare_replay` row | Result | Numbers |
|---|---|---|
| D1.1.1 | PASS | HTTP 200, 8 events to `message_stop`, no mismatch header; age 53 s |
| D2.1.1 | PASS | total 16594 in both; original 2/4630/11962, replay 2/0/16592 |
| D3.1 | SKIP | 1 complete attempt(s), 2 needed |
| D4.1 | SKIP | 1 attempt(s) with a text answer, 2 needed |
| D1.2.1 | PASS | HTTP 200, 155 events to `message_stop`, no mismatch header; age 51 s |
| D2.2.1 | PASS | total 16627 in both; original 4/3458/13165, replay 4/0/16623 |
| D3.2 | SKIP | 1 complete attempt(s), 2 needed |
| D4.2 | SKIP | 1 attempt(s) with a text answer, 2 needed |
| D1.3.1 | PASS | HTTP 200, 35 events to `message_stop`, no mismatch header; age 50 s |
| D2.3.1 | PASS | total 17495 in both; original 4/868/16623, replay 4/0/17491 |
| D3.3 | SKIP | 1 complete attempt(s), 2 needed |
| D4.3 | SKIP | 1 attempt(s) with a text answer, 2 needed |
| D1.4.1 | PASS | HTTP 200, 44 events to `message_stop`, no mismatch header; age 48 s |
| D2.4.1 | PASS | total 17645 in both; original 4/150/17491, replay 4/0/17641 |
| D3.4 | SKIP | 1 complete attempt(s), 2 needed |
| D4.4 | SKIP | 1 attempt(s) with a text answer, 2 needed |
| D1.5.1 | PASS | HTTP 200, 406 events to `message_stop`, no mismatch header; age 46 s |
| D2.5.1 | PASS | total 17824 in both; original 4/179/17641, replay 4/0/17820 |
| D3.5 | SKIP | 1 complete attempt(s), 2 needed |
| D4.5 | SKIP | 1 attempt(s) with a text answer, 2 needed |
