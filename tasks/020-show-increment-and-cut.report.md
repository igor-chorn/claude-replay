# Report 020 — `show`: the increment by default, `--history`, `--cut N`
Status: done

## Done
- `tools/show <run-dir> <flow>` prints the increment: one line `history: N messages = …` for the messages the log predicts, the new messages after it, `unchanged since flow N` for `system` (after the billing line, which is always printed) and for `tools`, `changed since flow N` and the content when they differ; `thread` and the response always.
- The guard: `show` checks the prediction for the packet it shows with the code of T2; a history that differs, or one that cannot be checked, is one line that says where or why, and the whole packet.
- `--history` (the whole packet), `--cut N` (default 500, 0 for no cut); `--full` is refused with the hint; the list takes neither option.
- `--autonomous`: the same two axes against the session's own requests and answers; `--verbatim`: `--history` accepted and without effect, `--cut` applies.
- Control characters other than newline and tab are printed as `\xNN`, on stdout and stderr; a `tool_addition` block prints its definition under the cut.
- `tools/conversation.py` now holds the history check of T2 (`compare_history`, `diff_json`); `rundata.compare_pair` calls it. `tools/stored.py` holds the readers of stored sessions and attempts; `compare_replay` and `show` both use it.
- `docs/HOWTO.ru.md`: the section on `show` rewritten, with the table of the four views and an invented example of an increment.

## Verified
- Tests: 569 pass offline (546 before; 23 new in `tests/test_show.py`). They cover each item of the brief: the four views and what they differ in; the history line after a plain step, after a tool loop, for `continue` and for a first request; `system` and `tools` unchanged and changed, the billing line; the guard for a message altered, dropped, added in the middle, an assistant message nobody answered, an answer cut short, a request file missing, the previous packet missing; `--cut 0`, `--cut 40`, bad values, `--full`; `--autonomous` in the four views with its own guard; `--verbatim` with `--history`; control characters; a stored replay that cannot be read.
- `verify` is unchanged by the move: `compare_pair` gives byte-identical results on all 67 pairs of the 22 recordings, before and after.
- `compare_replay` on the 9 runs with replays: 301 rows, the nine `compare_replay.json` files byte-identical to those of task 018; its synthetic tests pass unchanged.
- `show` on every recording under `logs/`, output thrown away, counts only; 999 calls, all exit 0 with an empty stderr and no control character in the output:
  - recording: 22 runs, 89 packets in each of the four views. History line in 38, standing for 339 messages in total; 29 `continue` packets; 22 first requests of a chain. Guard: 0.
  - sessions: 14, with 97 places in the four views; 26 not reached; of the 71 packets the history line is in 30, standing for 303 messages; 27 `continue`; 14 first requests. Guard: 0.
  - 73 verbatim attempts, each plain, with `--history` (same output) and with `--cut 0`.
  - In every packet the lines after the history line are the end of the whole packet, and a view without history line or unchanged section equals the whole packet.
- Secret check on the staged diff: no match. Nothing from `logs/` is staged; no output of `show` on a real run is in the commit or here.

## Deviations
- The guard also triggers when a message after the predicted prefix is neither a `user` nor a `system` message: T2 counts that as a difference no rule covers, and `show` uses its result as it is.
- A `continue` packet says `no history` in its `messages` line in both views, with and without `--history`: it is a fact about the packet.
- `tools` that changed are printed as today, by name; which definition changed is not said.
- Text is split into lines at newlines only (before: at every Unicode line separator), so that a carriage return or a form feed is made visible instead of becoming a line break. The line count of a tool result follows.
- A session or attempt whose stored JSON the shared reader cannot read is refused with the reader's own message.

## Findings
None: the guard did not trigger on a real recording.

## Open questions
None.

## Suggestions
- `show` could name the tools whose definition changed, in the `changed since` line.
