# Report 005 — Scenario A1-A2: chains and T2
Status: done

## Done
- Part A: the manifest has `cases_files`, a list of {file, sha256} for every cases file that gave a prompt; inventory reads this and both older manifest forms.
- Part B: `extract` assigns each inference record to a step, groups records into chains, and writes step, chain and position per record plus a list of chains to `extract/index.json`.
- Part C: `verify` prints `P1`, `P2.<step>`, `T1`, `T2.<n>` per pair, `T3.<step>`. T2 compares parsed JSON (messages prefix + assembled assistant message, system, tools, every other top-level key), tags each difference with the rule that covers it, implements R1 only, and prints every uncovered difference as path, kind, block type, lengths and sha256. A single-record run gives `T2 SKIP one record`.
- Two `clean` recordings of `A1-A2` (both allowed runs): `logs/20261130T115546Z-A1-A2`, `logs/20261130T120525Z-A1-A2`.
- HOWTO: per-step rows, T2 and its difference lines, step and chain in the extract index.

## Verified
- Tests: 108 pass offline. T2 passes on two-step and three-record runs built exactly as specified; a moved `cache_control` marker passes as R1 and is counted. T2 fails and names the JSON path after each mutation of request N+1: earlier message dropped, one character changed in the echoed text, thinking block dropped from the echo, system block changed, tool removed, top-level key changed or added; R1 does not hide another change of the same block. A record outside every step, a step that disagrees with the CLI output, a chain with a gap and a missing session header are errors. A P2 or T3 error in step 2 is reported as `P2.2` / `T3.2` only.
- Run 1: both steps exit 0, stderr empty, no retry event; step 2 was started with `--resume` and its request holds the first exchange (F-027). `verify`: P1, P2.1, P2.2, T1, T3.1, T3.2 PASS; T2.1 FAIL with 4 differences, each described. Run 2: the same rows and the same 4 differences.
- Single-case runs (clean, as-is, manual without manifest): all PASS, `T2 SKIP one record`.
- Secret check on the staged diff: no match; nothing from `logs/` staged.

## Deviations
- Step assignment relies on the manifest: the step whose time window holds the start of the request (steps are separate processes run one after another). It is cross-checked against the CLI output: the message id must not be listed by another step. Without a manifest the step is the one whose CLI output lists the message id. A record that fits no step keeps step null, gets an error, makes `extract` exit 1 and T1 FAIL.
- Chains are keyed by session id header, agent id header and request class, which survive `--resume` (F-026); order inside a chain is request start time. "Gap" means a chain with records in two steps and none in a step between them: `extract` exits 1 and a row `T2` FAILs.
- Beyond the task text: an `assistant` message in the new tail is a T2 difference ("no logged response produced it"). Without this a missing record in the middle of a chain passed T2.
- Run 2 made 9 requests to endpoints not seen before, one on a new host (F-033). They were added to the class table as `plugin_directory`; before that P1 failed on run 2, as decided.

## Findings
F-025 one `main` request per step, nothing auxiliary · F-026 session id and chain key survive `--resume` · F-027 `messages` of request 2 · F-028 system block 1 and two bookkeeping keys · F-029 R1 not needed · F-030 scope of CLI `result` fields · F-031 cache read vs creation · F-032 thinking block with empty text · F-033 plugin directory requests

## Open questions
Four differences keep T2 at FAIL. Proposed rules, none implemented:
1. `messages[i].content`: an array holding one text block becomes a string with the same text (seen on the `system`-role message; its `cache_control` goes with the block). Proposed R2: equal if the string equals the text of the single block and the block has no key besides `type`, `text`, `cache_control`.
2. `system[0].text`, the billing-header line. Proposed R3: compare field by field; `cch`, `cc_turn_index`, `cc_prompt_id`, `cc_prev_req` may differ; better, check them: `cc_prompt_id` = the request's `x-claude-code-prompt-id` header, `cc_prev_req` = the previous response's `request-id` header.
3. `diagnostics.previous_message_id`. Proposed R4: must equal the message id of the previous response of the chain (null on the first record). This is a check, not an exemption.
4. `data_flow.previous_message_ids`. Proposed R5: must be the list of message ids of the earlier responses of the chain. Seen with one id only.
5. Is `plugin_directory` (public, unauthenticated, appears under `clean`) accepted as default traffic?

## Suggestions
- R1 is still unobserved (F-029); scenario A1-A5 should show it on the third request, together with the echo of a thinking block (F-032).
- F-031 (request 2 reads no cache written by request 1) may follow from differences 1 and 2; worth a look in stage 3.
