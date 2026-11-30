# Report 002 — Capture without the addon; owner's HOWTO
Status: done

## Done
- `tools/tee_sse.py` and its tests deleted. `run_case` starts `mitmdump -w flows.mitm --set stream_large_bodies=1 --set store_streamed_bodies=true`, no `-s`, no `streams/` directory.
- `viamitm` also sets `HTTP_PROXY`.
- `inventory` reads bodies from `flows.mitm` only; the chunk column and the tee checks are gone; new section on `mitmdump.log` (TLS handshake failures per host, every other non-routine line).
- `docs/HOWTO.ru.md` rewritten: browsing a dump, the model's reply in readable form, saving bodies to files, manual two-terminal recording, new file table, token warning.
- Recordings (both allowed runs used): `logs/20261130T100743Z-A1` via `run_case`, `logs/manual` via the manual procedure of the HOWTO.

## Verified
- Tests: 15 pass offline. With exactly the options of `run_case`: first event reaches the client before the server sends the last one, and the body in the dump equals what the server sent (sha256), for a plain and a gzip stream; a 100 kB request body is in the dump byte-for-byte; a provoked TLS handshake failure is found in the log by inventory. Inventory fails on a truncated gzip body, a stream without `message_stop`, a missing body, an unknown host, an unknown SSE event or block type, a TLS failure line, a missing log.
- New A1 recording, from `flows.mitm` alone: inference request body present, valid JSON, 70,444 bytes (same as task 001); response body present, 760 bytes gzip, decompresses to 1,746 bytes, last event `message_stop`; CLI message id found, result usage equals final SSE usage (as F-010).
- Run: exit code 0, stderr empty, no retry event, one inference request answered 200, mitmdump exit 0.
- `inventory` on that run: exit 0, no problems, no TLS failures, no non-routine log lines; one note (telemetry flow cut off at exit, F-014).
- HOWTO: every viewing command was run against `logs/20261130T100743Z-A1`; the manual recording block was executed as written and produced `logs/manual` (16 flows, same reply as the CLI shows); mitmweb was started without a browser and checked through its API (22 flows loaded, inference body shown decompressed).
- Nothing in the repo refers to the addon outside `tasks/00*` and `docs/DECISIONS.md`. Secret check on the staged diff: no match. Nothing from `logs/` staged.

## Deviations
- The `streamed` column is dropped together with the chunk count: the dump does not record whether a body was streamed. The column now shows the response content-encoding.
- A TLS handshake failure is listed and also counted as a problem (non-zero exit), following P1. Other non-routine log lines are listed only.
- "Warning or error line" cannot be decided by level: written to a file, the mitmdump log has no level markers (F-018). Inventory lists every line that is not one of the known routine shapes instead.
- Gzip is decoded strictly with zlib, not with mitmproxy's decoder, which accepts a truncated stream (F-017).
- The first run made 6 requests to endpoints not seen before (F-019); they were added to the class table (classes `account`, `skill_registry`, two more `client_config` paths).
- FINDINGS F-008 to F-010 now cite the new recording, so they no longer point at files written by the addon.

## Findings
F-015 request bodies are streamed too and stored complete · F-016 streamed body stored as gzip, shown decoded by mitmdump · F-017 mitmproxy's gzip decoder tolerates truncation · F-018 TLS handshake failure text in the log · F-019 the set of non-inference requests varies between runs · F-020 no other difference from task 001

## Open questions
1. F-019: some non-inference requests appear only in some runs, so one recording does not show the full host/path list. Should P1 accept any path of the known table, as inventory does now, or should a path seen for the first time stop the run until it is reviewed?
2. Should a TLS handshake failure where the client merely hung up during the handshake (second text in F-018; possible when the CLI exits) count against P1 like a rejected CA, as it does now?

## Suggestions
- `tools/extract` (task 003) can replace the two `uv run python -c` blocks in the HOWTO.
