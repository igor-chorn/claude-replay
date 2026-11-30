# Task 007 — Recording with the API key, the replay tool, first replay

Read `docs/DECISIONS.md` (section "2026-11-30 (after report 006)") and, in
`docs/PLAN.md`, the checks table (D1–D4, K), the rules table and "Replay
rules". Report 006 is accepted; its three open questions are answered there.

This is the first task that spends the owner's API credits. The budget below
is a hard limit.

## Goal

1. Record scenario `A1-A5` with the API key instead of the subscription login.
2. Build `tools/replay`.
3. Replay two records of that recording, once each, to learn whether the API
   accepts a replay at all (D1) and whether the token totals match (D2).

## Part A — follow-ups from report 006 (offline)

- Remove R1 from `verify`.
- R5: exactly one entry, the previous response's message id.
- R0: chain-start conditions as worded in the plan, row `T2.0` per chain, also
  on a single-record run (which no longer reports `T2 SKIP`).
- Tests adjusted; the recordings of tasks 003, 005 and 006 still pass.

## Part B — the key

- `run_case --auth subscription|key`, default `subscription`.
  `--key-file PATH`, default `~/.claude_key/key_2026_11_30`.
- With `--auth key` the tool reads the file and puts `ANTHROPIC_API_KEY` into
  the environment of the `claude` child process only. It refuses to start if
  the file is missing, empty, or readable by group or others.
- The key value is never printed, logged, written to the manifest or to any
  derived file, and never passed on a command line. You never open the file
  yourself (CLAUDE.md, rule 4).
- After the run the manifest's auth kind must say `api_key` (decided from the
  header name seen in the dump, as before). If a `--auth key` run turns out to
  be `oauth`, the run is invalid: stop and report.
- `extract` redacts `x-api-key` like the other credential headers; the secret
  check before commit applies as always. Note in the HOWTO that `flows.mitm`
  of a key run contains the key in clear, like the token before.

## Part C — `tools/replay`

Two separate actions.

**`replay send <run-dir> --record K`** — one request, costs money.

- Refuses a run whose manifest auth kind is not `api_key`.
- Sends the raw recorded request body of record K, byte-for-byte, as `POST`
  to `https://api.anthropic.com` plus the recorded path and query.
- Headers: the recorded `anthropic-version`, `anthropic-beta` and
  `content-type`; `x-api-key` from the key file; our own `user-agent`
  (`claude-replay/<version>`). Nothing else from the recording.
- No retry, no fallback, no second attempt with other headers.
- Stores under `<run-dir>/replay/<record>/<attempt>/`: the headers sent
  without the key, sha256 of the body sent, status, response headers, the raw
  response body, and the time. Works the same for an error response.
- `--mutation NAME` (for task 008, implement now, do not use live): sends a
  deliberately damaged copy of the body and stores which mutation it was.
  Mutations: `drop-last-exchange` (remove the last assistant message and the
  user message before it, keeping the final prompt), `halve-system-message`
  (cut the text of the `system`-role message in `messages` to half).
- Prints one line: status, and for an error the error type and message.

**`replay check <run-dir>`** — offline, free, repeatable.

- Recomputes from the stored responses and prints rows as `verify` does:
  `D1.<record>`, `D2.<record>`, `D3.<record>` per attempt, `D4.<record>` when
  three attempts of a record exist (otherwise SKIP with the count), `K.<name>`
  for mutation attempts. Definitions are in `docs/PLAN.md`; implement them as
  worded there.
- Writes `replay.json`; exit 1 on any FAIL.
- Uses the same assembler and known-type lists as `extract`. An unknown type
  in a replay response is an error.

## Tests (offline, with a local fake API server)

- The request that reaches the server: path and query as recorded, body
  sha256 equal to the recorded body, exactly the allowed header names plus
  the transport headers of the HTTP library, the key in `x-api-key`.
- The key does not appear in any file under the run directory, nor in stdout
  or stderr, for a 200, a 400 and a connection error.
- Refusals: run with auth kind `oauth`; key file missing, empty, or
  group-readable.
- `check` on synthetic stored responses: D1 pass and fail (400, `error`
  event, truncated stream); D2 equal and unequal totals with a different
  cache split; D3 same and different `stop_reason`, an unexpected `tool_use`;
  D4 with three attempts inside and outside the thresholds, and SKIP with two;
  K: rejected → PASS, different total → PASS, same total → FAIL.
- Each mutation produces valid JSON that differs from the original in the
  described way only.

## Live part — order matters

1. `run_case A1-A5 --auth key` (profile `clean`). `extract`, `verify`.
   If `verify` has a FAIL, stop here and report; do not replay.
2. `replay send --record 1`. If the status is not 200, stop: record the
   status, error type and message, and report. Do not send anything else.
3. `replay send --record 5`.
4. `replay check`.

Do steps 2–3 right after step 1, within a few minutes.

## Budget (hard limit)

- At most 2 runs of scenario `A1-A5` with `--auth key` (the second only if
  the first was invalid for a reason you can name).
- At most 4 `replay send` requests in total, no `--mutation`.
- Nothing else touches the API. Your own session stays on its usual login:
  never export the key in your shell.

## Acceptance criteria

- All tests pass offline.
- A key recording of `A1-A5` with auth kind `api_key`, five steps exit 0, and
  `verify` all PASS (extend the class table for endpoints that only appear
  with a key, each with a finding).
- `replay send` executed for records 1 and 5, or stopped at the first
  non-200 as described.
- `replay check` output included in the report as row names and results.
- Secret check passes, including a search of the staged diff and of the
  report for the key's prefix; nothing from `logs/` is committed.
- HOWTO: recording with the key, `replay send`, `replay check`, what each
  costs, where the key lives.

## Record in docs/FINDINGS.md

- **Key vs subscription** for the same scenario: model, `anthropic-beta`
  value, header names, top-level body keys, billing-line fields, classes and
  hosts of non-inference requests, number and request class of inference
  requests per step, usage numbers per request (compare with F-039).
- **D1**: status of each replay; on rejection the error type and message
  verbatim (they are not secrets), and which request it was.
- **D2**: the three input-side numbers of original and replay, and the totals.
- **D3**: `stop_reason` and block types of original and replay.
- Lengths of original and replay answers, and whether the replay response
  contains a thinking block where the original did.
- Anything in a replay response that the original response did not have
  (headers by name, SSE event types, body keys).

## Out of scope

Replaying all records, three attempts per record, live mutations (task 008),
categories other than A.
