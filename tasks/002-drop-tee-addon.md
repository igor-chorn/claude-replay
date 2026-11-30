# Task 002 — Capture without the addon; owner's HOWTO

Read `docs/DECISIONS.md` (section 2026-11-30) first.

## Goal

Remove `tools/tee_sse.py`. mitmproxy records everything itself into
`flows.mitm`, which becomes the single source of truth for a run and can be
read back with `mitmdump` alone. Bring `docs/HOWTO.ru.md` in line with that.

## Changes

1. **Capture command.** `run_case` starts `mitmdump -w flows.mitm` with
   `--set stream_large_bodies=1` and `--set store_streamed_bodies=true`, and
   no `-s`. No `streams/` directory any more.

2. **Delete** `tools/tee_sse.py` and its tests.

3. **`viamitm`** also sets `HTTP_PROXY`.

4. **`inventory`** takes response bodies from `flows.mitm` only.
   - Drop the chunk count column and the tee size/sha256 checks.
   - An inference flow whose response body is missing, does not decompress,
     or does not reach `message_stop` is a problem (non-zero exit).
   - List TLS handshake failures found in `mitmdump.log` (host, count). Any
     other warning or error line in that log is listed too, uninterpreted.

5. **`docs/HOWTO.ru.md`** — rewrite the affected parts, in Russian, for the
   owner. It must show, with commands that you have actually run:
   - how to look through a whole dump with `mitmdump -nr`: list of flows,
     filters, headers, full bodies;
   - how to see the model's reply to `/v1/messages` in readable form straight
     from the dump (it is stored gzip-compressed; show whichever way really
     works — `--flow-detail`, `mitmweb`, or a short `mitmdump`/`uv run`
     one-liner that prints or saves one body);
   - how to save one request body and one response body to files;
   - the manual two-terminal recording, with the new options and without the
     addon;
   - the updated table of files in `logs/<run-id>/`;
   - the warning that detailed output shows the `authorization` token.
   Remove every mention of `tee_sse.py`, `streams/` and `.chunks.jsonl`.

## Tests (offline, synthetic)

- With a local test server that emits SSE events with pauses, and `mitmdump`
  started with exactly the options `run_case` uses: the client receives the
  first event before the server has sent the last one (not buffered), and the
  body stored in the dump equals what the server sent (sha256), for both a
  plain and a gzip-encoded stream.
- A request body of about 100 kB sent through the same setup is in the dump,
  byte-for-byte. (`stream_large_bodies` may stream requests as well; this
  guards the request side.)
- Inventory tests adapted; a stored response body that is truncated or missing
  makes inventory fail.

## Allowed API usage

At most 2 runs of `claude -p "Say hello."`, existing profile (`as-is`).

## Acceptance criteria

- All tests pass offline; nothing in the repo refers to the addon any more.
- One new A1 recording where, reading only `flows.mitm`:
  - the inference request body is present, valid JSON, and about as large as
    in task 001 (F-002);
  - the inference response body is present, decompresses, and ends with
    `message_stop`;
  - the CLI message id and result usage match it, as in F-010.
- The run exits with code 0, without retries or stream errors.
- `inventory` on that run: exit 0, no problems.
- Every command in `docs/HOWTO.ru.md` was run against that recording.
- Secret check passes; nothing from `logs/` is committed.

## Record in docs/FINDINGS.md

- Whether `stream_large_bodies=1` streams the request body too, and whether
  the stored request body is complete.
- In which form the streamed response body is stored in the dump (as received,
  gzip) and how `mitmdump` shows it at each `--flow-detail` level.
- What mitmdump writes to its log for a TLS handshake failure (provoke one in
  a test, offline), so that inventory matches the real text.
- Anything that differs from the task 001 recording apart from the missing
  `streams/` directory.

## Out of scope

The `clean` profile, `extract`, `verify` (task 003), multi-step recordings,
replay.
