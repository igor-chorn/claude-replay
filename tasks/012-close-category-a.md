# Task 012 — Close category A: the reworded mutation

Read `docs/DECISIONS.md` (section "2026-12-02 (after report 011)") and, in
`docs/PLAN.md`, row D4 of the checks table and the last bullet of "Replay
rules". Report 011 is accepted; its three open questions are answered there.

## Goal

One K mutation did not apply to the `dev` recording. Reword it, send it once,
and state whether the category gate for A is met.

## Part 0 — offline

- `drop-last-exchange` as now worded in the plan: remove the last `assistant`
  message and everything before it back to and including the nearest `user`
  message; keep the final prompt and whatever follows the removed answer. It
  refuses only when there is no `assistant` message, or no `user` message
  before it.
- D4 and D4a: three text replays or SKIP (the reason gives the count).
- Tests: the mutation on a fable-shaped conversation (user, assistant
  adjacent) removes the same two messages as before; on a haiku-shaped one
  (user, system, assistant) it removes three; the result is valid JSON and
  nothing else changes; the refusals. D4 with two texts is SKIP.
- `compare_replay` again on the four recordings that have replays; say which
  rows changed (expected: `D4a.1` of the subscription recording becomes SKIP,
  nothing else).

## Part 1 — one request

On the `dev` key recording of task 011, `logs/20261202T120214Z-A1-A5`,
without recording again:

1. `replay --record 5 --mutation drop-last-exchange`
2. `compare_replay`

The recording is hours old by now. If the request is rejected, record the
status and the error type and message verbatim and stop; do not make a new
recording.

## Budget (hard limit)

1 `replay` request, plus 1 repeat for a 429 or 529. No recording.

## Acceptance criteria

- Tests pass offline.
- The request was sent, or the reason it was not is given.
- The report shows the K rows of the `dev` recording (both mutations) and
  the age of the recording at the time of the request.
- The report ends with the category gate, one line per item: met or not met.
- HOWTO updated where the wording changed. Secret check passes; nothing from
  `logs/` is committed.

## Record in docs/FINDINGS.md

- The K result of the reworded mutation: status, input total against the
  original's, whether the prefix-mismatch header came, and how many messages
  the mutation removed.
- The age of the recording, and that a recording this old replays (or not).

## Out of scope

Anything else. No new category.
