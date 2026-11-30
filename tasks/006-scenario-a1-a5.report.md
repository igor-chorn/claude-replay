# Report 006 — Rules R2–R5 and scenario A1-A5
Status: done

## Done
- Part A: `verify` implements R2, R3, R4 and R5 as worded in the plan, next to R1. R2 is an equivalence; R3–R5 take their value out of the plain comparison and check it against the log, also when the value did not change. A broken rule is printed as "<path>: Rn violated: <what>" and named in the row; the PASS reason lists how often each rule applied.
- Part B: one `clean` recording of `A1-A5`: `logs/20261130T130734Z-A1-A5` (1 of 2 allowed runs).
- HOWTO: what the rules allow, the `rules applied` counts, the `[Rn violated]` lines; the note about the failing A1-A2 is gone.

## Verified
- Tests: 140 pass offline. Each rule passes on a pair built to match it (R2 in both directions; R5 also with only the last ids). T2 fails and names the rule after: R2 — string one character off, block with an extra key, array of two blocks; R3 — wrong `cc_prompt_id`, wrong or missing `cc_prev_req`, `cc_prev_req` on the first record, `cc_turn_index` decreased, `cch` of a wrong form, another field changed, a field added or removed, no billing line, an unchanged line; R4 — wrong, null or missing id, non-null on the first record; R5 — unknown id, wrong order, last entry not the previous record's, empty, missing, non-empty on the first record. A five-record chain with the middle record removed: the pair across the hole fails with "R3, R4, R5 violated", the pair after it with "R5 violated".
- Both `A1-A2` recordings of task 005, not recorded again: every row PASS, T2.1 with "rules applied: R2 x1, R3 x1, R4 x1, R5 x1". Stage 2 is closed.
- `A1-A5`: five steps, all exit 0, stderr empty, no retry event, one inference request per step.
- `verify` on it: 16 rows, all PASS — P1, T1, P2.1–P2.5, T3.1–T3.5, T2.1–T2.4, each T2 row with R2 x1, R3 x1, R4 x1, R5 x1. No difference outside R1–R5.
- Single-case recordings (clean, as-is, manual): unchanged, PASS with `T2 SKIP one record`.
- Secret check on the staged diff: no match; nothing from `logs/` staged.

## Deviations
- R2 is applied to the messages taken from request N only, as the rule is worded. The assistant message assembled from response N is compared without it; a string there would be an uncovered difference.
- R3–R5 fail when the key or the billing line is absent, since the predicted value is then not there. The first-record conditions (no `cc_prev_req`, null id, empty list) are checked in the first pair of a chain; a run with a single record has no pair and does not check them.
- R3 treats the billing fields as a set: the order of fields is not compared.
- The second allowed run was not used.

## Findings
F-034 T2 passes on all pairs under R2–R5 · F-035 R1 still unobserved; where the markers sit · F-036 thinking block echoed exactly · F-037 R5 lists the last id only · F-038 bookkeeping keys, no server-state handle found · F-039 growth and cache reads · F-040 A4 and A5 answers use context · F-041 new CLI event type `thinking_tokens`, nothing else new

## Open questions
1. R1 has no observation behind it after five steps (F-035): the marker never moves on an equal block, the block itself turns into a string (R2). Keep R1 as a rule without evidence, or remove it until a category shows it?
2. R5 as worded allows any ordered subset of earlier ids that ends with the previous one; observed is exactly one id (F-037). Tighten R5 to "exactly the previous response's id"?
3. The first-record conditions of R3–R5 are not checked on single-case runs (no pair). Should they become part of T1 for the first record of every chain?

## Suggestions
- F-039: request 2 is the only one that does not read back what its predecessor wrote; in both scenarios that is the pair where the `system`-role message changes form. Worth keeping in mind for D2.
- F-036: thinking text is empty in the stream and in the echo; only the signature travels. A replay (D1) depends on the recorded signatures being accepted.
