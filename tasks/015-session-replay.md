# Task 015 — Session replay

Read `docs/DECISIONS.md` (the two sections dated 2026-12-03 on the autonomous
replay session and "after report 014"), `CLAUDE.md` rule 9, and in
`docs/PLAN.md`: checks S1–S4 and SK, rule R7, "Category gate", and in "Replay
rules" everything from "The replay session is autonomous" to "What this
costs". Report 014 is accepted; its four open questions are answered in the
decisions.

This task spends the owner's API credits. The budget is a hard limit.

## Goal

Replay a whole run as a session of its own: the replay sends its own answers
as history and its own ids, and takes from the recording only what the client
supplied, plus the content of tool results. Build it, test it offline, then
try it on the `dev` recordings that exist: category A first, then category C.

## Part A — `replay --session` (offline)

`replay <run-dir> --session` replays the main chain of a run, step by step
and request by request, as the plan describes under "How a session replay
runs". `--attempts N` runs N sessions one after another, each with its own
session id. `--max-requests` applies to the whole call. `--adapt
oauth-to-key` as before, required for a subscription recording.

1. **What is sent.** Every part of every request comes from the source named
   in the plan's table "Where each part of a replayed request comes from".
   Build a later `create` request from the replay's own conversation with the
   same code that rule R7 uses to rebuild a conversation, fed with the
   replay's requests and responses instead of the recorded ones.
2. **The script.** After each response, compare its decision with the
   recorded response at the same place and act as the plan says: same tools
   by name and number → send the recorded results; text where tools were
   recorded → the step ends early, go on with the next step; tools without a
   fitting recorded result → stop the session, outcome `diverged`.
3. **No recorded model output and no recorded id may leave.** Before each
   request is sent, check the body against the recording: none of the
   recorded message ids, request ids, `tool_use` ids, thinking signatures,
   session id or prompt ids may occur in it, and no `assistant` message of
   the body may be one that the recording holds. If the check fails, do not
   send; that is a bug to fix, not to pass over. The check itself is stored
   with the request (counts, not values).
4. **What is stored**, under the run directory, per session and per request:
   the body sent and its sha256; which fields were filled from where (paths
   and sources, no values); the response raw, with status and headers; the
   place in the script; and per session a summary: outcome of each step
   (`follows`, `ended early`, `diverged`, `not reached`), requests sent, ids
   made. The summary is JSON.
5. **Stopping.** A request that is not answered with 200 and a complete
   stream ends the session (429/529: one repeat after a minute). Divergence
   ends the session. Neither is an error of the tool.
6. **`--session --mutation halve-system-message`** damages the first request
   of the session and sends that request only (for SK).
7. **`compare_replay`** gives rows `S1.<session>`, `S2.<session>`,
   `S3.<step>`, `S4.<step>`, `SK`, as worded in the plan, and for S2 the
   table of later requests: place in the script, replay total, recorded
   total, difference. Adapted sessions get rows of their own (`S1a` …).
   Session rows are counted apart from the old D rows, which stay readable.
8. **`replay` without `--session`** stays as task 014 left it.

**Tests** (offline, with the local fake API server, which now answers by a
script of its own):

- a run without tools, the server answering with texts that differ from the
  recorded ones: every later request carries the server's answers, not the
  recorded ones; ids as the table says; the first request differs from the
  recorded one only in session id and prompt id;
- a run with a tool loop, the server calling the same tool with another
  input: recorded results go out with the server's `tool_use` ids; the next
  step's full request holds the server's `tool_use` blocks and the recorded
  results;
- two tool calls in one response; a thinking block with signature echoed in
  a later full request (the server's, not the recorded one);
- outcomes: `ended early` (text instead of a recorded call) and the session
  goes on; `diverged` for another tool name, another number of calls, a call
  where the recording ended, a further call when the recorded results are
  used up; `not reached` for the steps after;
- the leak check: a planted recorded id or recorded answer stops the request;
- subscription shape: `data_flow` fields and edges filled with own ids;
- `compare_replay`: each S row passing and failing; S2's table; SK.

## Part B — live, `dev`, API key recordings

Use the recordings that exist; record nothing.

1. Category A: `logs/20261202T120214Z-A1-A5` — `replay --session
   --attempts 3`, then `--session --mutation halve-system-message`.
2. Category C: `logs/20261203T110919Z-C1-C5` — the same two commands.
3. Category C: `logs/20261203T110857Z-C4` — `replay --session --attempts 3`.
4. `compare_replay` on each.

Begin with one session of item 1 alone. If one of its requests is rejected,
stop and report the status and the error type and message verbatim; do not
change what is sent to get it accepted.

## Part C — live, subscription recording, adapted

5. `logs/20261202T133149Z-C1-C5` — `replay --session --adapt oauth-to-key`,
   one session. A rejection here is a result: record it and end this part.

## Budget (hard limit)

- At most 75 requests in total: item 1 up to 16, item 2 up to 31, item 3 up
  to 15, item 5 up to 10, and 3 repeats for 429/529.
- No recording. Nothing else touches the API.

## Acceptance criteria

- Part A: tests pass offline; the earlier recordings still pass `verify`;
  `compare_replay` still reads the stored record-by-record replays.
- Parts B and C: executed, or stopped at a named condition.
- The report states for each run: sessions, requests sent, the outcome of
  every step in every session, and the S rows with their numbers. Tables in
  `tasks/015-session-replay.tables.md`.
- The report ends with the `dev` item of the category gate, for A and for C:
  each condition met or not met.
- Nothing a tool or the model printed appears in the report, tables or
  findings. HOWTO updated. Secret check passes; nothing from `logs/` is
  committed.

## Record in docs/FINDINGS.md

- **Acceptance**: status of every request; on rejection the error type and
  message verbatim and which request it was (first, later full, `continue`).
- **First request**: input / cache creation / cache read and total, replay
  against recording. Is the total equal although the session id and the
  prompt id differ?
- **Later requests**: per place in the script, replay total against recorded
  total, and how the difference relates to the difference in length of the
  answers so far.
- **Outcomes**: per run and step, how many sessions follow the script, end
  early, diverge; where a divergence happened and of which kind; how many
  tool calls had an input identical to the recorded one.
- **Final answers**: lengths and the S4 numbers per step.
- **Thinking**: does a replay's own thinking block, echoed in a later full
  request, pass without the prefix-mismatch header?
- **Threads**: is a `continue` request with the replay's own ids accepted;
  usage of a `continue` request against the recorded one.
- **Age**: how old each recording was; the category A recording is a day old.
- **The adapted session**: as above, and anything that differs from a
  session on a key recording.
- **SK**: status and input total of the damaged first request.
- Tokens spent over all requests.

## Out of scope

`confirm` runs and closing a category (task 016), new recordings, sending a
request without `cch`, other categories.
