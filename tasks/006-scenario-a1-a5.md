# Task 006 — Rules R2–R5 and scenario A1-A5

Read `docs/DECISIONS.md` (section "2026-11-30 (after report 005)") and the
allow-list table in `docs/PLAN.md` first. Report 005 is accepted; all five
open questions are answered there. The recordings of task 005 are still on
disk and are needed here.

## Goal

Close stage 2 (T2 passes on the `A1-A2` recordings under the approved rules)
and do stage 3: record the whole scenario `A1-A5` and check it.

## Part A — rules R2–R5 in `verify`

Implement R2, R3, R4 and R5 exactly as worded in `docs/PLAN.md`. Keep R1.

- R3–R5 are checks, not exemptions: a value that is not the predicted one is
  a T2 FAIL that names the rule and the field.
- The output counts how often each rule applied, per pair.
- Any difference outside R1–R5 keeps T2 at FAIL, described as in task 005,
  with a proposed rule in the report. Do not implement new rules.

## Part B — scenario A1-A5

Record `A1-A5` with profile `clean`, run `extract` and `verify`.

## Tests (offline, synthetic)

- Each rule passes on a synthetic pair built to match it.
- T2 FAILs and names the rule after each of these: R2 — the string differs
  from the block text by one character, or the block has an extra key; R3 —
  wrong `cc_prompt_id`, wrong or missing `cc_prev_req`, `cc_prev_req` present
  on the first record, `cc_turn_index` decreased, `cch` of a wrong form,
  another field changed, a field added; R4 — wrong or missing previous
  message id; R5 — an id that no earlier response has, ids out of order, the
  last entry not the previous record's.
- A chain of five records with one record removed from the middle: T2 FAILs,
  and the output shows that R3, R4 or R5 caught it (not only the prefix
  comparison).

## Allowed API usage

At most 2 runs of scenario `A1-A5` with profile `clean` (10 `claude -p`
invocations in total). Nothing else.

## Acceptance criteria

- All tests pass offline.
- `verify` on both `A1-A2` recordings of task 005, without recording again:
  every row PASS, with the rule counts shown.
- One `clean` run of `A1-A5`: five steps, all exit 0, no retries.
- `verify` on it: P1, T1, and P2 and T3 for each step PASS. T2 for each of the
  four pairs: PASS, or FAIL with every uncovered difference described.
- HOWTO updated where usage or output changed. Secret check passes; nothing
  from `logs/` is committed.

## Record in docs/FINDINGS.md

- **R1**: is a moved `cache_control` marker observed between any pair? Where
  do the markers sit in each of the five requests?
- **Thinking echo**: for every response that contains a `thinking` block,
  how the next request echoes it — present or dropped, text and signature
  equal or not.
- **R5 shape**: `data_flow.previous_message_ids` in each request — all
  earlier ids, or the last few?
- **Bookkeeping keys**: for `thread`, `data_flow`, `diagnostics`,
  `context_management`, `output_config` and `metadata`, the key names and
  value types (no values), and which of them change from request to request.
  In particular: does anything look like a reference to state kept on the
  server (an id that is not a message id, request id, session id or prompt id
  already known from the log)?
- **Growth**: per request, body size, number of `messages`, and the four
  usage numbers; per step, how many of the input-side tokens were read from
  cache. Does request 3 read what request 2 wrote (compare with F-031)?
- **Answers use context**: for A4 and A5 only a yes/no judged from structure
  you can state without quoting — for example the script of the A4 answer
  (Cyrillic or not) and the length of the A5 answer against A3.
- Anything in steps 3–5 that steps 1–2 did not show (new request classes,
  new SSE or block types, new CLI event types).

## Out of scope

Replay and anything that needs the API key, new allow-list rules, categories
other than A.
