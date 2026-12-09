# Decisions

Owner of this file: planning chat. Newest first. One entry = date, decision, reason.

## 2026-12-09 (show: increment and cut)

- **Report 019 is accepted**, together with the change the owner made after
  it (every section printed, blocks cut at 500 characters).
- **`show` has two options for two axes** (owner): what is printed — the
  increment (default) or the whole packet (`--history`) — and how much of a
  block — `--cut N`, default 500, 0 for no cut. `--full` is removed; it said
  what `--cut 0` says.
- **The increment is guarded** (planning chat): "history plus something new"
  is what the log predicts, not what is assumed. `show` checks the prediction
  for the packet it shows, with the code `verify` uses for T2, and prints the
  whole packet with a line saying where when the history is not the predicted
  one. Reason: compaction, cleared tool results, dropped thinking blocks or a
  changed system prompt would rewrite history; none has been seen yet, and a
  view that hid it would be worse than no view.
- **Report 019's open questions**: a `tool_addition` block prints its
  definition, under the cut; control characters in captured text are made
  visible. Its suggestion, one reader of stored replays for `show` and
  `compare_replay`, is taken.

## 2026-12-08 (tools/show)

- **A viewer, `tools/show`** (owner): a compact reading of a run as a
  conversation — prompt, tool call, tool result, answer — for the recording
  and for stored replays. Reason (owner): cases such as C5 give output that
  changes from run to run, and it could only be read through mitmweb or by
  opening the JSON files.
- **It reads the traffic JSON only** (owner): the extract made from
  `flows.mitm`, and the stored replays. Not the CLI output. Reason: the
  project is about the traffic log; the viewer should show what the log
  holds.
- **Not `inventory`** (planning chat): `inventory` is safe to quote because it
  shows structure only; a tool that prints content is kept apart, and its
  output is never quoted in reports.
- **No `verify` gate on it**: a recording that fails `verify` is the one most
  worth looking at.
- **The view is by packet, not by scenario** (owner, later the same day): the
  argument is a flow number; the whole request is printed, history included,
  and the whole answer; nothing is cut; without a flow number the tool lists
  the packets. By default only `messages` and the response are shown;
  `--full` adds the `system` blocks, the tool names, `thread` and the texts
  of `system`-role messages. The first brief of task 019, a view by scenario,
  was replaced before it ran.
- **Which flows there are to show**: every request to the model that the
  extract holds (`POST /v1/messages`), whatever its chain. Other traffic is
  in the dump only; extracting it is a separate piece of work if wanted.

## 2026-12-08 (after report 018)

- **Report 018 is accepted.** Two replay tools, the reduced options and the
  new names are in place; 22 recordings pass `verify` and 9 runs give the
  same `compare_replay` rows as before.
- **Earlier findings keep their wording** (report 018, open question):
  `tools/replay` and the removed options in `docs/FINDINGS.md` are history
  and are not reworded. The decisions of 2026-12-07 say what the old names
  mean.
- **`--list` refuses where sending would refuse** (the implementing agent's
  reading): accepted.

## 2026-12-07 (owner's proposals; replay tools)

- **`replay` becomes two tools**, `replay_autonomous` and `replay_verbatim`
  (owner asked, planning chat recommended). Reason: the two ways share
  nothing for the user, and "never mixed" becomes structure instead of a
  check on flags. `compare_replay` stays one tool.
- **Fewer options** (owner accepted the planning chat's list). Gone: `--all`
  (`replay_verbatim` without `--record` sends every full record), `--adapt`
  (a subscription recording is adapted by itself and says so), `--mutation`
  (replaced by `--damaged` on `replay_autonomous`; verbatim requests are no
  longer damaged), `--busy-wait` and `--timeout` (fixed), `--base-url`
  (hidden, for tests). Kept: `--attempts`, `--force`, `--key-file`,
  `--max-requests` with a default of 200 as a guard against a mistake.
  New: `--list`. Without `--list` a replay tool sends: its name says what it
  does.
- **Names** (owner): the folder `steps/` of a run becomes `cli_output/` (the
  owner's `agent_output/`, renamed on the planning chat's remark that
  "agent" already means other things here); `NNN.response.events.jsonl`
  becomes `NNN.response.sse.jsonl`; the model roles are `dev-model` and
  `confirm-model`. Stored recordings are not renamed on disk; the tools read
  both names. "dev" and "confirm" in earlier entries mean the two roles.
- **A third role, `top-model` = `claude-fable-5-2`** (owner asked whether the
  top model should be allowed). Optional; the category gate does not ask for
  it. Reason: it is the model the owner's account gets by default, and so far
  only category A has seen it.
- **Changes to the tools outside a task** (the `extract` size print of
  2026-12-07) are welcome as wishes; they go into the next task so that they
  come with tests and a report.
- **The next category is not chosen yet**; task 018 is housekeeping and
  belongs to no category.

## 2026-12-04 (after report 017)

- **Category C is closed.** Both gate items met; nothing forced is among the
  evidence. The owner is reminded of the gate; the next category is the
  owner's choice.
- **`--verbatim` is for `create` records** (report 017, question 1). A
  recorded `continue` request is refused at every age (F-102). `--verbatim
  --all` leaves `continue` records out and says so; one can still be sent by
  naming it, and its row is expected to fail. To be done in the first task of
  the next category.
- **No closer bound on how long the server holds a thread** (question 2).
  Reason: between 10 s and 10 min 40 s is enough to know that verbatim
  `continue` is not usable; the autonomous replay does not depend on it.
- **`my-logs/` is added to `.gitignore`** (the implementing agent's
  suggestion). Reason: the owner's manual runs sat in the repository root
  unignored; a recording holds the key and full prompts, and the repository
  is public. Nothing from it was ever tracked.

## 2026-12-04 (after report 016)

- **Category A is closed again, by autonomous replay**: `dev` and `confirm`
  items both met.
- **Rule R1 comes back, narrow** (report 016, question 1): a `tool_result`
  block loses its `cache_control` key when it returns as history. Reason:
  observed now (F-093); it is what R2 already allows for a prompt and a
  system-role message. The autonomous builder follows the same rule, and its
  byte-for-byte check (F-080) must hold on the sonnet recording too.
- **S2 does not judge a request sent after a step that ended early**
  (question 2): the recording predicts no total for it. It is counted and
  named.
- **D3 does not ask for an identical tool input** (question 4): the plan says
  the input is reported and does not decide; the code is brought in line.
- **Whether a fresh `continue` record replays verbatim** (question 3) is
  tried in task 017 on a new small recording, at once and some minutes later.
- **The assembled answer is named `NNN.response.message.json`** (owner,
  2026-12-03, via the implementing agent). `format_version` 3; stored
  extracts are made again.
- **`replay --force`** (owner): the refusal after a failed `verify` names the
  flag, and the flag sends anyway. It overrides the `verify` gate only;
  forced results are marked and are not evidence. `compare_replay` takes the
  same flag.

## 2026-12-04

- **The `dev` item of the category gate asks for coverage (SC), not for one
  uninterrupted session.** The owner left the choice to the planning chat.
  Reason: the gate is about the log; each recorded request is checked by S1,
  S2 and SC, while an uninterrupted session depends on the model taking the
  recorded path. A change made after the data (report 015), and said so in
  the plan. With it, category C meets the `dev` item.
- **Literal replay is kept as an option** (owner): `replay --record K` and
  `--all` may send any record as recorded, later full requests and `continue`
  requests included. Reason (owner): the limit to the first record was
  artificial once the main mechanism, the autonomous session, exists.
  This lifts the limit set on 2026-12-03 and the "never sent as recorded" for
  `continue` records. The autonomous session stays the main way and the only
  one the gate looks at; a literal request says what recorded material it
  carries.
- **Open question 1 (replay strategy) is settled**: autonomous as the main
  way, literal beside it as an option.
- **Names** (owner): the two ways are `replay --autonomous` and
  `replay --verbatim`, with output in `replay_autonomous/` and
  `replay_verbatim/`. "Session replay" and "literal replay" in earlier
  entries and findings mean these two. `--session` is gone; `--record` and
  `--all` belong to `--verbatim`.
- **Every tool that writes names its output first** (owner): first line
  `created dir <path>` or `created file <path>`.

## 2026-12-03 (after report 015)

- **The session replay works.** 56 of 56 requests accepted with own ids and
  own history, on key recordings and, adapted, on a subscription recording.
- **S2 judges every request** (report 015, question 3): a later request must
  have the recorded total shifted by the difference in output tokens of the
  answers before it. Reason: F-083 holds in 44 of 44; it gives back the exact
  token comparison that the autonomous strategy was thought to cost.
- **A coverage row SC is added**: every place of the script sent in at least
  one session.
- **Gate wording — not decided by the planning chat.** Category C does not
  meet the `dev` item as fixed before the data (0 of 3 sessions run through).
  The planning chat proposes to ask for coverage (SC) instead of one
  uninterrupted session and says openly that this is a rewording after the
  data. The owner decides; until then both wordings are reported
  (question 1).
- **A step that ended early is not a divergence** (question 2): the session
  went on. The places of that step it did not send count as not reached for
  SC.
- **No further sessions are run on the `dev` recordings of category C for
  now.** Coverage is already complete there; more sessions would only chase
  an uninterrupted run.
- **The implementing agent's readings in report 015 stand**: the outcome
  `stopped`, the repeat on 429/529 inside a session, `edges[].source.id` as
  recorded, the R2 spelling.

## 2026-12-03 (after report 014; session replay specified)

- **The edges rule is part of R7** (report 014, question 1).
- **No K mutation can be sent for a scenario until the session replay
  exists** (question 2): intended.
- **`cch` is sent as recorded** (question 3). It is a per-request value the
  client computes; we cannot compute it. Damaged requests of category A went
  out with a stale `cch` and were accepted (F-053). Listed as an open
  question.
- **The session id inside `metadata.user_id` is made anew; the device and
  account ids stay** (question 4). Reason: they name the installation and
  the account, not the recorded session.
- **Checks for a session replay are S1–S4 and SK, and the category gate is
  reworded** (`docs/PLAN.md`), fixed before any session-replay data exists.
  Token equality is asked of the first request only. S3 and S4, which
  measure whether the model takes the same path again, are reported and do
  not decide the gate; the gate asks instead that at least one of three
  sessions runs through without diverging.
- **Script-following rule** for the session replay: same tools by name and
  number → recorded results; text where tools were recorded → the step ends
  early; tools without a fitting recorded result → the session stops.
- **Category A is replayed again as a session** before its closure counts
  under the new method; the existing key recordings are used, no new ones.
- **The implementing agent's readings in report 014 stand** (rule counts per
  part, T4 row placement, `format_version` 2).

## 2026-12-03 (autonomous replay session; owner's global principle)

- **The replay session is as autonomous as it can be** (owner, global
  principle). It does not send anything the model or the server produced in
  the recorded session: no recorded answers as history, no recorded thinking
  blocks, no recorded ids. Its history is its own answers. This widens the
  rule on ids below from ids to all model-made content.
- **One exception, named by the owner: tool results.** They come from the
  recording, because the replay does not execute tools.
- **The owner found the problem in category A**: its replays carried the
  recorded answers as history and three ids of the recorded session
  (`cc_prev_req`, `diagnostics.previous_message_id`, and under the
  subscription `data_flow.previous_message_ids`). The API accepted them; the
  method is nevertheless dropped.
- **Client-made ids of a session are made anew** (session id, prompt id).
  Reason: the same principle; they name the recorded session.
- **Until the session replay exists, `replay` sends only the first record of
  a chain.** Reason: it is the only record without recorded history or ids.
- **Cost, stated and accepted**: token-for-token equality of the input (D2)
  remains only for the first request of a session; after it the conversation
  is the replay's own. The record-by-record results of category A stand as
  they were recorded and are not repeated in that form.
- **Session replay is built on category A first, then category C** (task
  015). D2–D4, K and the category gate are reworded for it before its data
  exists.
- The proposal to clear the three bookkeeping ids and test that on five
  requests is withdrawn: the session replay makes it unnecessary.
- **`docs/OPEN_QUESTIONS.ru.md`** is started (owner): plan-level questions
  without a final answer, or with an answer whose price is worth coming back
  to. In Russian, written by the planning chat. First entry: the replay
  strategy, autonomous against literal — the autonomous one hardly refers to
  the original, the literal one does but lets tokens be compared. Autonomous
  is the decision; whether a literal replay is kept beside it as an extra
  check of the log is left open.

## 2026-12-03 (owner's rule on ids)

- **A replay refers only to ids of its own session** (owner). From the
  recording come texts, tool results and other content, not ids. A replay
  must not depend on what the server still holds of the recorded session; it
  should work long after the recording. This answers report 013, question 3.
- **The probe "send a `continue` request as recorded" is removed from task
  014** before it ran, and the `--as-recorded` flag with it. Reason: it would
  have referred to a message of the recorded session, which is exactly what
  the rule forbids; the planning chat had put it in as a fact-finding step
  and the owner rejected it.
- **A step with a tool loop is replayed as a session of its own**: in order,
  with the replay's own message and tool-use ids, and the recorded tool
  results as content. Not "rebuilt into one full request": the owner's rule
  asks for own ids, and this form sends what Claude Code sends.
- **Consequences, accepted**: replay inside a step is sequential; a replay
  can diverge from the recording when the model asks for other tools, and
  then the step stops; token totals of such requests are compared but exact
  equality is not presupposed.
- **The rule also covers the bookkeeping ids of a full request** (previous
  message id, previous request id). The byte-exact replays of category A
  sent them as recorded and stand as they are; from the session replay on
  they are the replay's own.
- **No new option for manual runs** (owner): the existing
  `run_case --logs-dir DIR` is enough. Manual runs are the owner's and are
  not evidence for a category gate.
- **`docs/SURPRISE.ru.md`** is started: what turned out different from what
  we thought and changed the plan. In Russian, for the owner, written by the
  planning chat. Entries so far: the thread continuation; `data_flow` absent
  with the key; a tool call instead of text on an identical request; the API
  accepting an altered history and only marking the answer.

## 2026-12-02 (after report 013)

- **A premise of the project is corrected.** Until now the plan assumed that
  every inference request carries the whole conversation. Inside a tool loop
  it does not: Claude Code continues a server-side thread and sends only the
  new messages (F-067). The log is still complete — the conversation can be
  rebuilt from it and Claude Code's own next full request confirms the
  rebuild (F-068) — but a `continue` record alone is not a replayable unit.
- **R6 and R7 are accepted** as proposed (report 013, questions 1 and 2);
  wording in `docs/PLAN.md`. R7 is the general form of the rule category A
  was checked by. Reason: T2 keeps its meaning — the log predicts every
  request — for both kinds of request.
- **T4 is added**: tool results in requests equal the CLI's `user` events
  (the implementing agent's suggestion; 14 of 14 in F-072). Reason: tool
  output is the one part of a request that neither the model nor Claude
  Code's prompt produces; it deserves a second source.
- **How a `continue` record is replayed is not decided yet** (question 3).
  First the facts, in task 014: does Claude Code continue threads under the
  API key, and what does the API answer to a `continue` request sent again.
  The planning chat's leaning, to be confirmed by the owner: the rebuilt full
  request is the real test of "the log is sufficient", because everything in
  it comes from the log; a `continue` request sent as recorded tests the
  server's memory.
- **`truncate-tool-result` waits for that decision** (question 4).
- **Fixture files are removed from the scratch directory after the last
  listing** unless asked to keep them. Reason: 17 MB per run in `/tmp`.

## 2026-12-02 (after report 012; category C opened)

- **Category A is closed.** Both gate items met on Claude Code 2.1.333
  (report 012). The owner was reminded of the gate before category C.
- **The fable key recording stays at 41 PASS and 1 SKIP** (report 012,
  question 1); no further replay. It is outside the gate.
- **Next category: C** (owner). Owner's decisions: no container; C1 on a
  fixture instead of the home directory; C4 checks and installs nothing;
  tools allowed up front by `--allowedTools "Bash,Read,Write,Edit,Glob,Grep"`
  for the whole category; replay does not execute tools; no comparison of two
  recordings of one case.
- **Known and accepted**: an allowed `Bash` can run any command as the owner's
  user on the VM, also outside the scratch directory. The prompts are harmless
  and name the current directory.
- **D3 for a tool call is fixed before any data**: `stop_reason`, block types
  and tool names decide; the tool input is reported, not judged.
- **The cases file gains two category-level keys**, `fixture` and
  `claude_args`. `fixtures/*.toml` are owned by the planning chat.
- **Category C starts with an exploration under the subscription login**, no
  replay, as category A did. Reason: it costs no credits, and the rules for
  tool loops should be written from what is seen.
- **A step gets a time limit** in `run_case`. Reason: an agent loop that does
  not end would otherwise run unattended.

## 2026-12-02 (after report 011)

- **Category A on `confirm` (sonnet): gate item met.** On `dev` (haiku): met
  except for the second K mutation, which the tool rightly refused.
- **`drop-last-exchange` is reworded** (report 011, question 1): it removes
  the last answer and everything back to the nearest `user` message. The gate
  keeps both mutations; task 012 sends the reworded one once. Reason: the
  mutation was written from the shape of a fable conversation; the gate
  should not be bent around a tool that did not fit.
- **D4 needs three text replays, otherwise SKIP** (question 2). Reason: with
  two, the "lowest replay pair" is the only pair, and two identical short
  answers make the threshold 0.5 — a FAIL that says nothing.
- **The adaptation `oauth-to-key` is complete with its one step** (question
  3). A subscription recording replays with the key once the OAuth beta value
  is dropped; `data_flow`, the 1-hour cache markers and the extended-cache
  beta value are accepted as they are (F-061, F-062).
- **Consequence, not yet a rule**: a recording under the subscription costs no
  credits and can still be replayed. The gate keeps asking for key recordings,
  because only those give the strict claim.
- **Claude Code updated itself from 2.1.332 to 2.1.333 between tasks.** The
  two runs of one gate should come from one version; the manifest records it,
  and a report says so when the versions differ.

## 2026-12-02 (after report 010)

- **Model mismatch is a problem only for `main` requests** (report 010,
  question 1); a response may carry the asked id with a date suffix. Other
  request classes are listed with their model. Reason: Claude Code may send
  auxiliary requests to another model by design.
- **`compare_replay` refuses an extract that `verify` has not passed**
  (question 2), like `replay`. Reason: the original side of every comparison
  comes from that extract.
- **The `dev` run of the category gate is recorded with the API key**, so that
  its 15 replays are strict. The adapted replay of a subscription recording is
  probed separately and is not part of the gate.
- **The implementing agent's readings stand**: `--attempts N` goes pass after
  pass; a batch stops on a missing or broken response too; the extra refusals
  of `replay`; `Ka` rows.

## 2026-12-02 (concept update, owner's decisions)

- **Every recording names its model.** Default `dev` = `claude-haiku-5-5`;
  a category is closed by a run on `confirm` = `claude-sonnet-5-5`. Ids in
  `models.toml`. Reason: cost, and a recording must not change when Claude
  Code's default model does. This replaces "Evidence recordings do not pin
  `--model`" (after report 006).
- **Category gate**: `dev` full matrix plus `confirm` short matrix (wording in
  `docs/PLAN.md`). The planning chat reminds the owner at every move to a new
  category. Category A, shown so far on `claude-fable-5-2` without `--model`,
  is reopened until it has both runs.
- **Accepted limits**: `claude-fable-5-2`, the account's default, is covered
  by category A only; so is the thinking-signature path if the two chosen
  models do not think in these scenarios.
- **`run_case --auth` is mandatory.** Reason: which login a recording used
  must be a stated choice, not a default.
- **Three tools, three jobs**: `verify` judges the recording, `replay` only
  sends, `compare_replay` judges the replays. `replay check` moves into
  `compare_replay`.
- **`replay` reads JSON only**, not the dump. The dump stays the source of
  truth; `replay` trusts an extract that `verify` has passed and re-checks the
  body's sha256. Reason: one interface between the stages, no mitmproxy and no
  recorded credential on the replay side, and a log format that another
  recorder could produce.
- **Recordings of both auth kinds can be replayed; the sending is always with
  the API key.** A subscription recording goes out only in adapted form, on an
  explicit flag, and its results are reported apart. This replaces "the tool
  refuses any other recording". Whether the API accepts such a request is
  untested; task 011 finds out. Sending with a subscription token from our
  code stays excluded.
- **Adaptation happens in `replay`, at send time, not in `extract`.** Reason:
  the extract must stay a faithful copy that `verify` can compare with the
  dump.
- **`inventory` states auth kind and model first.**
- **Report 009 is accepted**: 42 rows, all PASS under the reworded checks.

## 2026-11-30 (after report 008)

- **Category A is complete.** D1 and D2 pass on all 15 replays, K on both
  mutations. This is the proof that the logging is correct.
- **D3 and D4 are reworded after the data was seen; stated openly.** Under the
  wording fixed before the replay, D3 failed for 1 of 15 attempts and D4 (a)
  for 2 of 5 records, by 0.02 each. Those results stand in report 008 and
  F-050, F-051. The new wording applies from task 009 on.
- **D3 becomes one row per record: the recorded decision must be reproduced
  by more than half of the replays** (report 008, question 1). Reason: the
  deviating attempt was sent the same bytes and was billed the same input
  tokens as the two that agreed, so the difference is the model's sampling,
  not the log. A check that fails on sampling noise cannot tell us anything
  about the log. Deviations are still listed every time.
- **D4 (a) is loosened to "at least half the lowest replay pair"; the tight
  form is still printed** (question 2). Reason: as first written it compared
  a median of three with a minimum of three, which fails about one record in
  five when nothing is wrong (the implementing agent's estimate; the exact
  figure under exchangeability is 3 in 15). Three replays cannot support a
  sharp test, so D4 is kept as a coarse guard against an answer that is about
  something else.
- **A replay without a text answer is left out of D4** and counted in the
  reason (question 3). Reason: it made D4.5 pass for the wrong reason.
- **D1 also requires that the response carries no
  `anthropic-thinking-prefix-mismatch` header.** Reason: F-053 — the API does
  not reject a request whose history before a thinking block was altered; it
  accepts it and sets that header. Its absence on all 15 unmutated replays is
  the evidence that the recorded history matched what the model had signed.
- **A recording up to half an hour old replays fine.** Older is untested; the
  "replay within minutes" rule is dropped, the age is recorded instead.
- **A 429/529 attempt is SKIP in D1 and K** (the implementing agent's reading,
  confirmed).

## 2026-11-30 (after report 007)

- **R0 and R5 apply only to chains that carry `data_flow`** (report 007,
  question 1). A key request has no such key (F-042); it must then be absent
  from every request of the chain. R3 and R4 still tie each request to its
  predecessor. Reason: the rule was written from subscription recordings and
  stated more than the protocol guarantees.
- **The "stop on a verify FAIL" in task 007 did its job** but the FAIL was in
  our rule, not in the log: P1, P2, T1 and T3 passed and every T2 pair matched
  on prefix, R2, R3, R4. D1 is still unknown.
- **K mutations** (questions 2 and 3): last record of the main chain only;
  `halve-system-message` takes the first `system`-role message;
  `drop-last-exchange` refuses unless the two messages it removes are adjacent.
- **The six key-only endpoints of F-043 are default traffic** (question 4).
- **The existing key recording is replayed first, although it is no longer
  fresh.** Reason: it costs nothing to record again, and whether an hour-old
  recording still replays is itself worth knowing. A new recording is made
  only if a replay is rejected for a reason that points at age.
- **Task 008 continues to the full matrix on its own** if the first two
  replays pass D1 and D2; otherwise it stops and reports.

## 2026-11-30 (after report 006)

- **Stages 2 and 3 are closed.** Scenario `A1-A5` passes all 16 rows; the
  offline part of category A is complete under the subscription login.
- **R1 is removed** (report 006, question 1). Reason: an allow-list rule
  without an observation behind it only widens what T2 tolerates.
- **R5 is tightened** to exactly one entry, the previous response's message id
  (question 2, F-037).
- **Chain-start conditions become rule R0, row `T2.0`**, checked on the first
  record of every chain, also in a single-record run (question 3).
- **The owner's key file is `~/.claude_key/key_2026_11_30`** (replaces the path
  in the entry below). The tools take the path from `--key-file`, defaulting to
  this one, so a rotated key needs no code change.
- **Stage 4 is split in two.** Task 007 proves that a replay is accepted at
  all (D1) on two records before task 008 spends requests on the full matrix.
  Reason: D1 is the main unknown; if the API rejects a replay sent with only
  the three recorded headers, the plan changes and nothing more should be sent.
- **A rejected replay is a finding, not something to work around.** No
  `x-claude-code-*` or `x-app` headers are added to get a request accepted.
  Reason: our tool must not present itself as Claude Code.
- **D3 and D4 are defined by measurements** (see `docs/PLAN.md`). Reason: the
  implementing agent must be able to compute them without reading answers for
  meaning, and the thresholds must be fixed before the data exists.
- **Evidence recordings do not pin `--model`.** The key run uses whatever
  Claude Code chooses with that key; the replay sends the recorded body, so it
  uses the same model.

## 2026-11-30 (after report 005)

- **T2 rules R2–R5 are accepted** as proposed in report 005 (questions 1–4);
  exact wording in `docs/PLAN.md`. R2 is an equivalence of two spellings of
  the same content. R3–R5 are checks: the changed value must be the one the
  log predicts (prompt id header, previous `request-id`, previous message
  ids). Reason: each of them makes T2 stronger, not weaker — a missing record
  would now break R3, R4 and R5 as well.
- **`cch` in the billing-header line is exempt, form only.** Reason: it is a
  short hash whose input we do not know. If D1 later shows that the API
  rejects a replay because of it, that is a finding for the replay stage.
- **`plugin_directory` requests and the host `downloads.claude.ai` are default
  traffic** under `clean` (report 005, question 5).
- **The implementing agent's extra T2 rule stands**: an `assistant` message in
  the new tail of `messages` that no logged response produced is a difference.
- **Where the API key lives.** Not in shell start-up files and not in the
  repository: in `~/.config/claude-replay/anthropic-api-key`, mode 600. Tools
  that need it read that file and put `ANTHROPIC_API_KEY` into the
  environment of the one child process that needs it. Reason: a globally
  exported key would silently switch every `claude` session on the machine,
  including the implementing agent's own, to API billing, and would sit in
  every process environment. The implementing agent never reads, prints or
  copies that file itself. Used from stage 4 on; until then nothing reads it.

## 2026-11-30 (after reports 003 and 004)

- **Stage 1 is closed.** A `clean` run of case A1 passes P1, P2, T1 and T3.
- **`clean` is defined as `--safe-mode`, as found** (report 003, question 1).
  The plan no longer claims that the system prompt is "the default one";
  it claims that nothing personal reaches the session and the built-in tool
  list is unchanged. The one built-in agent and the ~2,100 characters that
  safe mode removes are not itemised now. Reason: for a logging proof the
  recording must be machine-independent, not identical to an everyday session.
  Revisit when a category needs agents (E, I) or MCP (H).
- **`mcp_directory` and `account` requests are default traffic** under `clean`
  (report 003, question 2).
- **The T2 allow-list is a table of named rules in `docs/PLAN.md`.** The
  implementing agent may implement only the rules listed there; any other
  difference stays a FAIL and comes back as an open question. Reason: what T2
  tolerates decides what T2 proves.
- **A manifest lists every cases file that contributed a prompt, each with its
  sha256** (report 004, question 1).
- **"Step" stays** as the word for one `claude -p` invocation inside a run.
- **Recordings are disposable until the evidence stage.** Evidence paths in
  FINDINGS are local hints; a finding stands on its date and Claude Code
  version. From stage 4 on, the recordings behind D1–D4 are kept.

## 2026-11-30 (after report 002)

- **Terms: category (A, B, ...), case (A1, A2, ...), scenario (several cases
  in one session, e.g. `A1-A5`), run (one recording).** Owner's wording.
  "Group" and "multi-step case" are no longer used.
- **Cases and scenarios live in `cases/<category>.toml`**, owned by the
  planning chat; `run_case` takes a case or scenario name, not prompt text.
  Reason: the prompt text is defined once, and a recording cannot carry a
  label that does not match what was sent.
- **P1 and paths that vary between runs** (report 002, question 1): any path
  in the known class table passes; a host or path seen for the first time is
  `UNKNOWN` and fails P1 until it is added to the table together with a
  finding. Reason: "unknown means error" stays, and one recording is not
  expected to show every optional request.
- **A TLS handshake failure of any kind fails P1** (report 002, question 2),
  including a client that only hung up during the handshake. Reason: a silent
  hang-up is also how a client that rejects our CA can look. None has occurred
  in a real recording; revisit only if it does. The remedy is to record again.

## 2026-11-30

- **The `tee_sse.py` addon is removed; mitmproxy writes the whole dump itself**
  (`stream_large_bodies=1`, `store_streamed_bodies=true`). Owner's decision.
  Reason: fewer moving parts and one file per run that `mitmdump` can read
  back; the second copy only guarded our own addon, not the capture as such.
  Given up: per-chunk timestamps, writing the stream to disk while it arrives,
  and the two-copy comparison in T1. This replaces the 2026-11-27 entries
  "Capture with ... a streaming tee addon" and "T1 ... gets a second copy".
- **TLS handshake failures are read from the mitmdump log**, not from an addon.
  Reason: no addon any more.
- **`docs/HOWTO.ru.md` is the owner's manual, written in Russian** and kept in
  step with the tools by the implementing agent.

## 2026-11-27 (after report 001)

- **Recordings use a `clean` profile by default** (answers report 001, open
  questions 1 and 2). No user-level `CLAUDE.md`, plugins or MCP servers in the
  recorded session; the default system prompt and built-in tools stay.
  Reason: 9 of 16 requests and part of the prompt came from this machine's
  personal configuration (F-013); evidence must not depend on it, and P1 needs
  a host list that is the same on any machine. MCP comes back later (group H)
  through an explicit, controlled MCP config, not through the user's setup.
- **Isolation must not touch credential files.** Reason: copying an OAuth
  credential into a second config directory risks token-refresh rotation
  logging the owner out. If `clean` is impossible under the subscription login,
  it waits for the API key.
- **`--bare` is a fallback only.** Reason: it changes the built-in tool set, so
  the session would no longer be ordinary Claude Code.
- **P2 compares ids both ways and result usage against summed final usage**
  (F-010). Reason: the CLI's per-message usage is the `message_start` snapshot.
- **T1 keeps the stream as received (gzip) and gets a second copy** via
  mitmproxy's `store_streamed_bodies`. Reason: two independent copies make the
  byte-exactness claim checkable.
- **Proxy env also sets `HTTP_PROXY`; TLS handshake failures are recorded.**
  Reason: both are ways traffic could escape the log unnoticed.
- **Report 001, open question 3** (role `system` message, `tool_addition`
  blocks, 18 beta values): no action now. Decided by D1 on the first
  recording made with an API key.

## 2026-11-27

- **Work split.** Planning in a separate chat; implementation by Claude Code on
  the owner's Ubuntu VM; hand-off through `tasks/` and reports in this repo.
  Reason: keep planning free of implementation detail.
- **Start with group A only**, in three stages (A1; A1→A2; A1→A5).
  Reason: each stage adds exactly one new thing, so a failure is easy to locate.
- **Correctness = complete + exact + sufficient**, checked by P/T/D/K checks in
  `docs/PLAN.md`. Reason: similarity of the final answer alone cannot
  distinguish a correct log from an incomplete one.
- **Capture with mitmproxy as a forward proxy plus a streaming tee addon**, not
  `-w` alone. Reason: a buffering proxy stalls Claude Code on long responses;
  with pass-through streaming mitmproxy does not keep the body, so we must tee it.
- **Group requests into chains by `x-claude-code-*` request headers** where
  present, not by guessing from the system prompt. Reason: documented and exact.
- **Independent reference for completeness is the CLI's own `stream-json`
  output** (per-message ids and usage). Reason: documented, and produced by a
  different code path than the proxy.
- **Replay only with an API key; never with a subscription token.**
  Reason: subscription OAuth is permitted only inside Anthropic's own apps.
- **Subscription recordings are for debugging; evidence uses API-key recordings.**
  Reason: the two kinds of traffic differ (beta header values, model used for
  auxiliary requests).
- **Public repository, so no recorded content in git.** Reason: logs contain
  credentials, account identifiers and full prompts.
