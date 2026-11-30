# Task 009 — D1, D3, D4 as reworded; recompute category A offline

Read `docs/DECISIONS.md` (section "2026-11-30 (after report 008)") and the
rows D1, D3 and D4 of the checks table in `docs/PLAN.md`. Report 008 is
accepted; its three open questions are answered there.

## Goal

`replay check` follows the new wording of D1, D3 and D4, and the stored
responses of the key recording are checked again. Offline only.

## Changes in `replay check`

- **D1**: additionally FAIL when the response has the header
  `anthropic-thinking-prefix-mismatch`. For a mutation attempt, print whether
  that header is present in the K row reason (it does not change K's result).
- **D3**: one row per record, `D3.<record>`, over the complete unmutated
  attempts: PASS when more than half of them reproduce the recorded decision.
  The reason gives the count ("2 of 3") and, for each deviating attempt, its
  number, `stop_reason`, block types and tool name. With fewer than two
  complete attempts: SKIP with the count.
- **D4**: uses only attempts that have a text answer; needs at least two,
  otherwise SKIP; the reason says how many attempts were left out. (a) PASS
  when the median original–replay similarity is at least half the lowest
  replay–replay similarity. (b) unchanged. The reason also prints
  "tight (a): yes|no" for the earlier threshold.
- Rows now have unique ids. The JSON keeps the per-attempt detail.

## Tests (offline)

- D1 fails on a 200 with the prefix-mismatch header.
- D3: 3 of 3, 2 of 3 (PASS, deviation listed), 1 of 3 (FAIL), 1 of 2 (FAIL),
  one attempt (SKIP); an attempt that failed D1 is not counted.
- D4: a text-less attempt is left out and counted; two text attempts suffice;
  one is SKIP; (a) at the new threshold, just above and just below; the tight
  line printed in both cases.

## Allowed API usage

None.

## Acceptance criteria

- All tests pass offline.
- `replay check` on `logs/20261130T145733Z-A1-A5`, recomputed from the stored
  responses: the full table in the report (row id, result, reason with
  numbers only).
- HOWTO updated. Secret check passes; nothing from `logs/` is committed.

## Record in docs/FINDINGS.md

One entry: the category A replay results under the new wording, next to the
results under the old one (F-050, F-051), and whether any of the 15 unmutated
responses carries the prefix-mismatch header.

## Out of scope

Sending anything, new recordings, other categories.
