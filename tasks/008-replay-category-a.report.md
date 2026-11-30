# Report 008 — Replay of category A
Status: done — Parts A, B and C executed. D1, D2 and K pass everywhere; D3 fails for one attempt of record 5, D4 for records 2 and 4.

## Done
- Part A: R0/R5 apply only to a chain with `data_flow`; mixed presence fails `T2.0`; without it the rows say "R5 not applicable". Mutations: last record of the main chain only, first system-role message, adjacent messages or refusal. `replay send` stores the age of the recording, `replay check` prints it on D1 and K rows.
- Part B and C on the existing key recording `logs/20261130T145733Z-A1-A5`: 17 of 20 requests (15 replays, 2 mutations). No new recording, no 429/529, nothing rejected.

## Verified
- Tests: 198 pass offline. `verify`: every row PASS on all eight recordings, key recording included (17 rows).
- Secret check on the staged diff and this report: no match; nothing from `logs/` staged. HOWTO updated.

## `replay check` (52 rows; age of the recording 1,583–1,759 s)
D1 reason = HTTP status, SSE events to `message_stop`. D2 = input/creation/read of the replay (total equals the original's in every row). D3 = stop reason, block types apart from thinking, thinking original→replay, answer characters original→replay.

| Rec.att | D1 | D2 (total) | D3 |
|---|---|---|---|
| 1.1 | PASS 200, 9 ev | PASS 2/6968/11962 (18932) | PASS end_turn, text, no→no, 32→38 |
| 1.2 | PASS 200, 9 ev | PASS 2/0/18930 | PASS end_turn, text, no→no, 32→38 |
| 1.3 | PASS 200, 8 ev | PASS 2/0/18930 | PASS end_turn, text, no→no, 32→32 |
| 2.1 | PASS 200, 137 ev | PASS 2/4800/14678 (19480) | PASS end_turn, text, no→no, 2008→1955 |
| 2.2 | PASS 200, 141 ev | PASS 2/0/19478 | PASS end_turn, text, no→no, 2008→1979 |
| 2.3 | PASS 200, 156 ev | PASS 2/0/19478 | PASS end_turn, text, no→no, 2008→2030 |
| 3.1 | PASS 200, 34 ev | PASS 4/1389/18961 (20354) | PASS end_turn, text, no→no, 484→451 |
| 3.2 | PASS 200, 34 ev | PASS 4/0/20350 | PASS end_turn, text, no→no, 484→466 |
| 3.3 | PASS 200, 38 ev | PASS 4/0/20350 | PASS end_turn, text, no→no, 484→486 |
| 4.1 | PASS 200, 42 ev | PASS 4/193/20350 (20547) | PASS end_turn, text, yes→no, 523→562 |
| 4.2 | PASS 200, 42 ev | PASS 4/0/20543 | PASS end_turn, text, yes→no, 523→561 |
| 4.3 | PASS 200, 43 ev | PASS 4/0/20543 | PASS end_turn, text, yes→yes, 523→557 |
| 5.1 | PASS 200, 163 ev | PASS 4/6128/14678 (20810) | **FAIL** replay `tool_use`: blocks `tool_use` (tool `Bash`) instead of `text`, yes→yes, 4226→0 |
| 5.2 | PASS 200, 324 ev | PASS 4/0/20806 | PASS end_turn, text, yes→yes, 4226→4463 |
| 5.3 | PASS 200, 280 ev | PASS 4/0/20806 | PASS end_turn, text, yes→yes, 4226→3765 |

| Row | Result | Reason: (a) median original–replay vs lowest replay–replay; (b) original length in [half shortest, twice longest] |
|---|---|---|
| D4.1 | PASS | 0.667 ≥ 0.667; 32 in [16, 76] |
| D4.2 | **FAIL** | 0.629 < 0.649; 2008 in [977.5, 4060] |
| D4.3 | PASS | 0.610 ≥ 0.584; 484 in [225.5, 972] |
| D4.4 | **FAIL** | 0.743 < 0.763; 523 in [278.5, 1124] |
| D4.5 | PASS | 0.409 ≥ 0.000; 4226 in [0, 8926] — the 0.000 comes from the tool-call replay 5.1, which has no text |
| K.drop-last-exchange | PASS | 200, accepted; total 20544 against 20810 |
| K.halve-system-message | PASS | 200, accepted; total 18589 against 20810 |

## Deviations
- A 429 or 529 attempt is SKIP in D1 and K (my reading of "says nothing about D1"); none occurred.
- D4 takes every complete unmutated attempt, also one that failed D3 and has no text. That makes D4.5 pass; with the two text replays alone (a) would read 0.446 < 0.452.
- "Main chain" for mutations = a chain with request class `main` and no agent id.

## Findings
F-048 D1 15 of 15 · F-049 D2 totals equal, first replay repeats the cache split · F-050 D3 14 of 15, one tool call · F-051 D4 numbers, Cyrillic share · F-052 thinking in replays · F-053 K: both accepted, other totals · F-054 response headers and tokens used

## Open questions
1. D3.5, attempt 1: the same body that twice gave a text answer once gave a `Bash` tool call (F-050). Is one deviating attempt in three a D3 failure, or does D3 need a rule for repeated attempts?
2. D4 (a) fails for records 2 and 4 by 0.02. Should the threshold stand as fixed, given the first suggestion below?
3. Should a replay without text count in D4 (it turned D4.5 into a PASS)?

## Suggestions
- D4 (a) compares a median of three with a minimum of three. If the original were just a fourth sample of the same kind, the two smallest of the six similarities fall on the original's side in about 1 case of 5 (my estimate, assuming exchangeable similarities), so about one FAIL in five records is expected without any defect.
- F-049: the first replay of records 1–4 reproduced the original's cache creation and cache read exactly. That is stronger evidence for D2 than the total alone.
- Age was 26–29 minutes for every request; whether an older recording replays is still untested.
