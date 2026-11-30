# Report 003 — Clean profile, extract, verify (A1)
Status: done

## Done
- Part A: `run_case --profile clean|as-is`, default `clean`. `clean` is the flag `--safe-mode`, nothing else; the manifest records `profile`, `profile_flags`, `profile_env`.
- Part B: `tools/extract <run-dir>` writes `extract/` (index with chain key and hashes; per inference flow the raw request, request metadata with credentials redacted, the decompressed stream, the events, the assembled message). Rebuilt from scratch on every call; exit 1 on anything unknown or incomplete.
- Part C: `tools/verify <run-dir>` prints P1, P2, T1, T3 with a one-line reason each, writes `verify.json`, exits 1 on any FAIL.
- `tools/rundata.py`: the code shared by inventory, extract and verify (class table, SSE parsing, strict decompression, the assembler, known-type lists for both sides).
- `docs/HOWTO.ru.md`: profiles, extract, verify; the two `uv run python -c` blocks are replaced by `extract`.
- Recordings (2 of 4 allowed runs): `logs/20261130T112004Z-A1` (clean), `logs/20261130T112805Z-A1` (as-is).

## Verified
- Tests: 78 pass offline. Assembler: text with `ping`; `tool_use` with input split over four deltas and with empty input; thinking with `thinking_delta` and `signature_delta` followed by `redacted_thinking` and text; `error` event mid-stream; truncated streams; unknown event, block and delta type and nine misplaced-event cases; request-side roles and block types. Verify turns FAIL after each mutation, also when extract is re-run afterwards: inference flow removed (P2, T1, T3), stored response truncated (P2, T1, T3), one SSE event dropped (T3), CLI result text edited (T3), CLI assistant event removed (P2), unknown host added (P1); plus a stale extract (T1), a usage mismatch (P2), clean with an `mcp` flow, a response-less non-telemetry flow and a TLS failure line (P1).
- Clean A1 recording: `system/init` lists 0 MCP servers and no user plugin; the user-level `CLAUDE.md` marker is absent from the inference request body; inventory shows no `mcp` flows (exit 0).
- `verify` on the clean recording: P1 PASS, P2 PASS, T1 PASS, T3 PASS.
- `verify` on as-is recordings (`…112805Z-A1`, and the two task 002 recordings): P1 PASS, P2 PASS, T1 PASS, T3 PASS; no FAIL to explain. Under as-is the user-configuration classes are not checked.
- Secret check on the staged diff: no match; nothing from `logs/` staged.

## Deviations
- The task 001 as-is recording is no longer on disk (removed outside these tasks), so verify was run on the as-is recordings of task 002 and on a new one.
- "No plugins" is met as "no user plugin": `system/init` still lists 4 plugins with source `@builtin`, which belong to Claude Code itself.
- `GET /api/directory/server-urls` moved from `mcp_registry` to a new class `mcp_directory`, because it is still requested under `clean` (F-023) while the other `mcp_registry` path is not. P1 under `clean` forbids `mcp`, `mcp_registry`, `plugin_registry`, `skill_registry`.
- Verify recomputes everything from the dump; from `extract/` it uses only the recorded hashes. A missing `extract/` is a T1 FAIL. No check yields SKIP yet.
- Verify compares usage on the four integer token fields only (F-024).

## Findings
F-021 `clean` is `--safe-mode` alone · F-022 clean vs as-is numbers for A1 · F-023 classes that remain under clean · F-024 what the stream and CLI output required · corrected F-019 (request size) and the note on class labels

## Open questions
1. `--safe-mode` also removes one built-in agent from `system/init` (5 instead of 6) and shrinks the fourth `system` block by about 2,100 characters; which part of that is user configuration and which is Claude Code's own default was not determined. Is that acceptable for "default system prompt stays as it is", or should the difference be itemised first?
2. `mcp_directory` and `account` requests remain under `clean`. Are they accepted as default traffic?

## Suggestions
- Run the as-is and clean recordings back to back whenever numbers are compared: the set of auxiliary requests drifts within minutes (F-019).
- The HOWTO note that a manual clean recording needs `--safe-mode` was not executed by hand; the same flag was exercised through `run_case`.
