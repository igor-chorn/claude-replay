# Report 012 — Close category A: the reworded mutation
Status: done — the one request was sent and K passes. Both gate items are met.

## Done
- `drop-last-exchange` removes the last `assistant` message and everything back to and including the nearest `user` message; it refuses only without an `assistant` message or without a `user` message before it.
- D4 and D4a need three text replays, otherwise SKIP with the count.
- `compare_replay` run again on the four recordings that have replays.
- One request: `replay --record 5 --mutation drop-last-exchange` on `logs/20261202T120214Z-A1-A5`. HTTP 200.
- Spent: 1 replay request of 1, no repeat, no recording.

## Verified
- Tests: 289 pass offline. New: a fable-shaped end loses the same two messages as before; a haiku-shaped one loses three; valid JSON, nothing else changes; an answer on the first exchange and a trailing answer; the two refusals; D4 with two texts is SKIP.
- K rows of the `dev` recording:

| Row | Result | Numbers |
|---|---|---|
| K.halve-system-message.5.4 | PASS | accepted; input total 17,921 against 20,149; prefix-mismatch header present; recording 70 s old |
| K.drop-last-exchange.5.5 | PASS | accepted; input total 19,956 against 20,149; prefix-mismatch header absent; recording 2,084 s (34 min) old; 3 messages removed (user, system, assistant), 11 of 14 left |

- `compare_replay` on the `dev` recording now: 42 rows, all PASS (D1 15, D2 15, D3 5, D4 5, K 2).
- Rows that changed their result on the recomputation, apart from the new K row:
  - haiku subscription recording: `D4a.1` FAIL → SKIP, as expected. Now 22 adapted rows, 13 PASS, 9 SKIP.
  - **fable key recording: `D4.5` PASS → SKIP — not expected by the task.** One of its three replays was the tool call without text (F-050), so only two have text. Now 42 rows, 41 PASS, 1 SKIP.
  - Nine SKIP rows keep their result and say "3 needed" where they said "2 needed". The sonnet recording: 20 rows as before.
- Secret check on the staged diff and this report: no match; nothing from `logs/` staged. HOWTO updated.

## Deviations
- None. The recording was 34 minutes old at the request, not hours.

## Findings
F-065 the reworded `drop-last-exchange` on haiku, and a 34-minute-old recording replays · F-066 two stored D4 rows change with the three-text rule

## Open questions
1. `D4.5` of the fable key recording is now SKIP (F-066). That recording is not part of the gate, but the plan's stage 4 says "42 rows, all PASS" for it. Should the plan say 41 PASS and 1 SKIP, or is one more replay of record 5 wanted?

## Suggestions
- None.

## Category gate
- `dev` run, full matrix: **met** — key recording on `claude-haiku-5-5`, `verify` 17 rows PASS, every record replayed three times (strict), `compare_replay` 42 rows all PASS, both K mutations on record 5 PASS.
- `confirm` run, short matrix: **met** — key recording on `claude-sonnet-5-5`, `verify` 17 rows PASS, every record replayed once, D1 and D2 PASS, D3 and D4 SKIP for want of attempts.
- Both gate recordings were made with Claude Code 2.1.333.
