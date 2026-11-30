# Report 009 — D1, D3, D4 as reworded; category A recomputed offline
Status: done

## Done
- `replay check`: D1 also fails on the response header `anthropic-thinking-prefix-mismatch`; K rows say whether that header came (result unchanged). D3 is one row per record: PASS when more than half of the complete unmutated attempts reproduce the recorded decision; deviating attempts are listed; fewer than two complete attempts is SKIP. D4 uses only attempts with a text answer (at least two, the rest counted in the reason), threshold (a) is half the lowest replay pair, "tight (a): yes|no" is printed, (b) unchanged.
- Row ids are unique: `D1.<record>.<attempt>`, `D2.<record>.<attempt>`, `D3.<record>`, `D4.<record>`, `K.<mutation>.<record>.<attempt>`. `replay.json` keeps the per-attempt numbers of D3 and D4 under `details`.
- HOWTO updated. Nothing was sent; no recording was made.

## Verified
- Tests: 208 pass offline; every case the task lists is covered — D1 on a 200 with the header; D3 3 of 3, 2 of 3 with the deviation listed, 1 of 3, 1 of 2, one attempt, an attempt that failed D1 not counted; D4 text-less attempt left out and counted, two texts suffice, one is SKIP, (a) exactly at the threshold and just below, the tight line in both cases.
- `replay check` on `logs/20261130T145733Z-A1-A5`, recomputed from the stored responses: 42 rows, all PASS, exit code 0 (table below).
- Secret check on the staged diff and this report: no match; nothing from `logs/` staged.

## `replay check` on the key recording
D1 = HTTP status, SSE events to `message_stop`, prefix-mismatch header, age of the recording. D2 = input/creation/read of the replay; the total in brackets equals the original's.

| Record.attempt | D1.r.a | D2.r.a |
|---|---|---|
| 1.1 | PASS 200, 9 ev, no header, 1594 s | PASS 2/6968/11962 (18932) |
| 1.2 | PASS 200, 9 ev, no header, 1644 s | PASS 2/0/18930 (18932) |
| 1.3 | PASS 200, 8 ev, no header, 1646 s | PASS 2/0/18930 (18932) |
| 2.1 | PASS 200, 137 ev, no header, 1643 s | PASS 2/4800/14678 (19480) |
| 2.2 | PASS 200, 141 ev, no header, 1651 s | PASS 2/0/19478 (19480) |
| 2.3 | PASS 200, 156 ev, no header, 1660 s | PASS 2/0/19478 (19480) |
| 3.1 | PASS 200, 34 ev, no header, 1659 s | PASS 4/1389/18961 (20354) |
| 3.2 | PASS 200, 34 ev, no header, 1661 s | PASS 4/0/20350 (20354) |
| 3.3 | PASS 200, 38 ev, no header, 1664 s | PASS 4/0/20350 (20354) |
| 4.1 | PASS 200, 42 ev, no header, 1662 s | PASS 4/193/20350 (20547) |
| 4.2 | PASS 200, 42 ev, no header, 1665 s | PASS 4/0/20543 (20547) |
| 4.3 | PASS 200, 43 ev, no header, 1668 s | PASS 4/0/20543 (20547) |
| 5.1 | PASS 200, 163 ev, no header, 1583 s | PASS 4/6128/14678 (20810) |
| 5.2 | PASS 200, 324 ev, no header, 1666 s | PASS 4/0/20806 (20810) |
| 5.3 | PASS 200, 280 ev, no header, 1700 s | PASS 4/0/20806 (20810) |

| Row | Result | Reason |
|---|---|---|
| D3.1 | PASS | 3 of 3 reproduce `end_turn`, `text`, no tool call; thinking original no, replays no/no/no |
| D3.2 | PASS | 3 of 3; thinking original no, replays no/no/no |
| D3.3 | PASS | 3 of 3; thinking original no, replays no/no/no |
| D3.4 | PASS | 3 of 3; thinking original yes, replays no/no/yes |
| D3.5 | PASS | 2 of 3; attempt 1 deviates: `tool_use`, block types `tool_use`, tool `Bash`; thinking original yes, replays yes/yes/yes |
| D4.1 | PASS | 3 texts, 0 left out; (a) 0.667 ≥ 0.333 (half of 0.667), tight yes; (b) 32 in [16, 76] |
| D4.2 | PASS | 3 texts, 0 left out; (a) 0.629 ≥ 0.324 (half of 0.649), tight no; (b) 2008 in [977.5, 4060] |
| D4.3 | PASS | 3 texts, 0 left out; (a) 0.610 ≥ 0.292 (half of 0.584), tight yes; (b) 484 in [225.5, 972] |
| D4.4 | PASS | 3 texts, 0 left out; (a) 0.743 ≥ 0.382 (half of 0.763), tight no; (b) 523 in [278.5, 1124] |
| D4.5 | PASS | 2 texts, 1 left out (attempt 1); (a) 0.445 ≥ 0.226 (half of 0.452), tight no; (b) 4226 in [1882.5, 8926] |
| K.drop-last-exchange.5.4 | PASS | 200, accepted, total 20544 against 20810; header absent; 1734 s |
| K.halve-system-message.5.5 | PASS | 200, accepted, total 18589 against 20810; header present; 1759 s |

## Deviations
- An attempt that failed D1 gets `D2 SKIP` and is counted neither in D3 nor in D4 (the task says so for D3; I applied the same to D4).
- K rows print the header for every attempt that got a response, also a rejected one.
- A text answer for D4 is a non-empty concatenation of the text blocks.

## Findings
F-055 category A under the reworded D1, D3, D4; no prefix-mismatch header on the 15 unmutated responses

## Open questions
None.

## Suggestions
- D3 with exactly two complete attempts fails on "1 of 2"; three attempts per record avoid that case.
