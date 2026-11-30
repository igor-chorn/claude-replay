# Task 008 — Replay of category A

Read `docs/DECISIONS.md` (section "2026-11-30 (after report 007)") and, in
`docs/PLAN.md`, the rules table (R0, R5) and "Replay rules". Report 007 is
accepted as `partial`; its four open questions are answered there. You were
right to stop.

## Goal

Find out whether the API accepts our replays (D1) and whether they match the
recording (D2, D3, D4), and run the online part of K.

## Part A — offline corrections

- R0 and R5 as now worded in the plan: they apply to a chain that carries
  `data_flow`; `data_flow` present in some requests of a chain and absent in
  others is a FAIL; for a chain without it the row reason says
  "R5 not applicable".
- Mutations as now worded in the plan: last record of the main chain only;
  `halve-system-message` takes the first `system`-role message;
  `drop-last-exchange` refuses unless the two messages are adjacent.
- `replay send` stores the age of the recording (time since the original
  request) with each attempt; `replay check` prints it.
- Tests adjusted. All earlier recordings pass `verify`, and the key recording
  `logs/20261130T145733Z-A1-A5` now passes every row.

If the key recording still has a FAIL after Part A, stop and report.

## Part B — first replay (2 requests)

On the existing key recording, without recording again:

1. `replay send --record 1`
2. `replay send --record 5`
3. `replay check`

Stop and report, sending nothing more, if either request is not answered
with 200 and a complete stream (D1), or if D2 fails for either. Exception: a
429 or 529 may be sent once more after a minute.

If a request is rejected with an error that points at the age of the
recording (for example an expired or invalid thinking signature), you may
make one new key recording of `A1-A5`, verify it, and repeat steps 1–3 on it
right away. State in the report why you judged the error to be about age.

## Part C — full matrix (only if Part B passed D1 and D2 for both records)

4. Bring every record 1–5 to three unmutated attempts in total (13 more
   requests after Part B).
5. `replay send --record 5 --mutation drop-last-exchange`
6. `replay send --record 5 --mutation halve-system-message`
7. `replay check`

Stop early if an unmutated request is rejected; a rejected mutation is an
expected outcome and does not stop anything.

## Budget (hard limit)

- At most 20 `replay send` requests in total, mutations and repeats included.
- At most 1 new key recording of `A1-A5`, only under the condition in Part B.
- Nothing else touches the API.

## Acceptance criteria

- Part A: tests pass offline; `verify` all PASS on the key recording.
- Part B executed, and Part C executed or skipped for the stated reason.
- The report gives the `replay check` table: every row id, result and reason
  (numbers only, no answer text).
- Secret check passes; nothing from `logs/` is committed. HOWTO updated where
  usage or output changed.

## Record in docs/FINDINGS.md

- **D1** per attempt: status; on rejection the error type and message
  verbatim; the age of the recording at that moment.
- **D2** per attempt: the three input-side numbers and the total, next to the
  original's. Does the split between cache creation and cache read behave as
  expected over the three attempts?
- **D3** per attempt: `stop_reason` and block types, original vs replay.
- **D4** per record: answer lengths of the original and the three replays;
  the similarities between replays and between original and replays; for
  record 4 the share of Cyrillic letters in each answer.
- **Thinking**: for each attempt, whether the replay response has a thinking
  block and whether the original had one.
- **K**: for each mutation the status and, on rejection, the error type and
  message verbatim; on 200 the input-side total against the original's.
- Response headers of a replay by name, compared with the original response.
- Cost: sum of input, cache-creation, cache-read and output tokens over all
  replay requests.

## Out of scope

Changing which headers a replay sends, new rules, retries beyond the one
allowed for 429/529, categories other than A.
