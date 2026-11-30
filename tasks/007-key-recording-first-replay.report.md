# Report 007 — Recording with the API key, the replay tool, first replay
Status: partial — the key recording fails T2 under R0 and R5, so, as the task orders, no replay was sent. D1 is still unknown.

## Done
- Part A: R1 removed from `verify`; R5 is "exactly one entry, the previous response's id"; R0 is row `T2.0` for the first record of every chain, also on a single-record run (`T2 SKIP` is left only for a run without any chain).
- Part B: `run_case --auth subscription|key`, `--key-file` (default `~/.claude_key/key_2026_11_30`). The key goes to the `claude` steps only, as `ANTHROPIC_API_KEY`; missing, empty or non-owner-accessible file refuses before anything starts; a `--auth key` run whose requests are not `api_key` ends as "run is invalid". Shared reader: `tools/keyfile.py`.
- Part C: `tools/replay send` and `tools/replay check` (D1–D4, K), both mutations, `--base-url` for tests. `extract` prints and stores a record number (`record=K`), which `--record` takes.
- Live: one key recording, `logs/20261130T145733Z-A1-A5` (1 of 2 allowed runs). `replay send`: 0 of 4.
- Class table: six key-only endpoints added (F-043). HOWTO: key recording, replay, costs, key location, new T2 rows.

## Verified
- Tests: 187 pass offline. New: R0 (six conditions broken, on one and two records, row per chain, lost first record), R5 strict, moved marker now fails; key handling in `run_case` (key only in the dump, refusals, invalid run); `replay` against a local fake API — request as recorded (path, query, body sha256, exactly 5 header names plus `host` and `content-length`, key from the file and not the one in the recording), key absent from every file and from stdout/stderr for 200, 400, 502 and a refused connection, one request per call, refusals (oauth, no manifest, bad key file, unknown record), mutations change only what they describe, and every D1–D4 and K case the task lists.
- Recordings of tasks 003, 005, 006: all rows PASS, now with `T2.0` (A1-A5: 17 rows).
- Key recording: auth kind `api_key`, five steps exit 0, one `main` request per step. `verify`: P1, P2.1–P2.5, T1, T3.1–T3.5 PASS; **T2.0 FAIL** (R0) and **T2.1–T2.4 FAIL** (R5), all five for one reason: `data_flow.previous_message_ids` is missing (F-042). Prefix, R2, R3, R4 hold in every pair.
- `replay check`: nothing to report — no attempt exists.
- Secret check on the staged diff and this report (the three patterns of `CLAUDE.md`): no match; nothing from `logs/` staged. The key file was never opened by me, so the key's prefix was searched as the standard prefix of Anthropic keys, which is the first of those patterns.

## Deviations
- Stopped after live step 1, as the task says for a `verify` FAIL. I added the endpoints (allowed) but did not touch R0/R5.
- Row ids repeat: `T2.0` once per chain, `D1.<record>`–`D3.<record>` once per attempt (chain or attempt number is in the reason and in the JSON).
- D4 uses every complete non-mutation attempt once there are three or more; lengths are characters; words are `\w+`, lower-cased. D3 ignores only `thinking`, not `redacted_thinking`.
- D2/D3 are SKIP when D1 failed. K is SKIP for an attempt without any response, FAIL for a 200 that is neither an error event nor a complete stream.
- `run_case` refuses `--pass-env ANTHROPIC_API_KEY`; `run_case` and `replay send` scan their output files for the key afterwards.

## Findings
F-042 no `data_flow` key with the API key · F-043 six key-only endpoints, three gone · F-044 key vs subscription: headers, beta, billing fields · F-045 13 tools, second system-role message · F-046 usage and cache with the key · F-047 answers and CLI events with the key

## Open questions
1. With the key Claude Code sends no `data_flow` at all (F-042). Should R0 and R5 hold only when the chain's requests carry `data_flow`, with its absence in the whole chain accepted? R3 and R4 still tie every request to its predecessor. Until decided, a key recording cannot pass T2 and nothing is replayed.
2. From record 2 on a key request has two system-role messages (F-045). `halve-system-message` says "the" system-role message; the tool refuses when there is not exactly one. Which one, or both?
3. `drop-last-exchange` on record 2 removes `messages[0]`, the first user message, because a system-role message sits between it and its answer. Intended?
4. Are the six endpoints of F-043 default traffic under `clean` with a key?

## Suggestions
- The next key recording must be new: replay should follow within minutes, and this one is now old. It cost 0.31 USD by the CLI's count.
- F-046: the requests that do not read back the whole cache are those where a system-role message turns from blocks into a string.
