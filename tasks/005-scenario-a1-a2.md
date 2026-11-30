# Task 005 — Scenario A1-A2: chains and T2

Read `docs/DECISIONS.md` (section "2026-11-30 (after reports 003 and 004)")
and `docs/PLAN.md` first: stage 1 is closed, `clean` is now defined as you
found it, and the T2 allow-list is a table in the plan. Reports 003 and 004
are accepted; their open questions are answered in that section.

## Goal

Record scenario `A1-A2` (two steps, the second with `--resume`) and make
`verify` handle a run with several steps: P1, P2, T1, T3 as before, and T2
for the first time.

## Part A — small follow-ups

1. Manifest: list every cases file that contributed a prompt, each with its
   sha256 (replaces the single `cases_file` pair; old manifests stay readable).

## Part B — several steps and chains in `extract`

- Assign every inference record to a step. Say in the report what the
  assignment relies on (time window, session id, message ids in the step's
  CLI output) and what happens to a record that fits no step: that is an
  error, not a guess.
- Group inference records into chains and order them inside a chain. A chain
  is one conversation as the model sees it; a `--resume` in a new process
  continues the same chain. The chain key from stage 1 (session id, agent id,
  request class) may or may not survive `--resume` — find out, record it, and
  build the grouping on what is actually stable.
- The index lists, per record: step, chain, position in the chain.

## Part C — T2 in `verify`

For every pair of consecutive records N, N+1 in a chain, compare parsed JSON:

1. **messages** — `messages` of request N+1 must equal: `messages` of
   request N, then the assistant message assembled from response N, then new
   content (the next user prompt, tool results, injected `system`-role
   messages). Report where the expected prefix stops matching.
2. **system** and **tools** — the arrays of request N+1 against request N.
3. **other top-level keys** of the request body — list the keys whose values
   differ.

Every difference found is either covered by a rule of the allow-list in
`docs/PLAN.md` or makes T2 FAIL. Rules:

- Implement **R1** only (a `cache_control` key added, removed or changed on a
  block that is otherwise equal). Count how often it applied.
- For any other difference: T2 stays FAIL. Describe it structurally in the
  output (JSON path, kind: added / removed / changed, block type, lengths,
  sha256 of the two values) and propose a rule in the report under "Open
  questions". Do not implement the rule, and do not weaken the comparison to
  make the run pass. A failing T2 with a precise description is a good result
  for this task.

New content at the end of `messages` is not a difference, but list what it
consists of (roles, block types, counts), so that injected material is
visible.

`verify` reports P2 and T3 per step and T2 per pair; the table stays one row
per check with the per-step or per-pair detail in the reason, or one row per
step — your choice.

## Tests (offline, synthetic)

- Two-step and three-record synthetic runs: T2 passes when request N+1 is
  built exactly as described; R1 differences pass and are counted.
- T2 FAILs after each mutation of request N+1: an earlier message dropped;
  one character changed in the echoed assistant text; a `thinking` block
  dropped from the echoed assistant message; a `system` block changed; a
  tool removed; a top-level key changed. The output names the JSON path.
- A record that belongs to no step, and a chain with a gap, are errors.
- P2 and T3 per step: an error in step 2 is reported for step 2, not step 1.

## Allowed API usage

At most 2 runs of scenario `A1-A2` with profile `clean` (4 `claude -p`
invocations in total). Nothing else.

## Acceptance criteria

- All tests pass offline.
- One `clean` run of `A1-A2` where both steps exit 0 without retries, and the
  answer to A2 is visibly a continuation of the same session (step 2 was
  started with `--resume`, and its request contains the first exchange).
- `verify` on that run: P1, P2, T1, T3 PASS for both steps. T2: PASS, or FAIL
  with every difference described as above.
- `verify` on a single-case run still works; T2 is then SKIP with the reason
  "one record".
- HOWTO updated where usage changed. Secret check passes; nothing from
  `logs/` is committed.

## Record in docs/FINDINGS.md

- How many inference requests each step makes, their request classes, and
  whether step 2 makes any request that step 1 did not (titles, summaries,
  compaction).
- Session id across `--resume`: the CLI `session_id` and the
  `x-claude-code-session-id` header in step 1 vs step 2.
- How request 2 relates to request 1: where `cache_control` markers sit in
  each; whether the echoed assistant message equals the assembled one
  (block types, any dropped or added blocks, thinking and signatures);
  what the new tail of `messages` consists of; differences in `system`,
  `tools` and other top-level keys.
- CLI `result` usage in step 2: does it cover step 2 only, or the whole
  session? Same for `num_turns` and cost fields.
- Input-side usage of request 2 vs request 1 (cache read vs cache creation).

## Out of scope

Scenario `A1-A5`, replay, allow-list rules other than R1, categories other
than A.
