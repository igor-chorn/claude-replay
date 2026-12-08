# Report 019 — `tools/show`: look at one packet
Status: done

## Done
- `tools/show <run-dir>`: the list of packets, one line per inference flow of the extract, every chain.
- `tools/show <run-dir> <flow>`: `REQUEST` with the `system` blocks, the tool names, `thread` and every message with its blocks, and `RESPONSE`; at most 500 chars of each block, with a line that says how many are left out; `--full` lifts the limit and changes nothing else (see Deviations).
- `--autonomous [N]`: the list of a session's requests with the step outcomes at the end, and the packet a session sent at the place of a flow; a place not reached is said with the outcome of its step.
- `--verbatim [K]`: the `RESPONSE` part of an attempt.
- Reads `manifest.json`, `extract/` (format 4) and the stored replays through `extracted.py` and `streams.py`; no `verify` gate; writes nothing and prints no "created" line.
- `tests/test_show.py`, on a synthetic run with invented texts.
- `docs/HOWTO.ru.md`: a section on `show` with the commands, every line explained, an invented example.

## Verified
- Tests: 546 pass offline (517 before; 29 new). They cover every item of the brief: the list with a chain of another class; a first `create`, a later `create` with its history, a `continue` with two tool results and the flow each answers, an error result, thinking with and without text, two tool calls, a non-`Bash` tool; 500 lines printed in 500 with `--full`; the limit of 500 chars in every place a block stands, and that the two views differ in nothing else; `--autonomous` list, packet and a place not reached; `--verbatim` accepted and rejected; a recording that fails `verify`; the refusals; an unknown block type.
- What it opens is checked with an audit hook over every view: nothing under `cli_output/` or `steps/`, not `flows.mitm`; no file of the run changes.
- On every recording under `logs/`, output thrown away, counts only: 22 runs; 22 lists; 89 packets, each also with `--full`; 14 sessions: 14 lists and 97 places, each also with `--full` (26 of the 97 not reached, said so); 73 verbatim attempts. Exit 0 and an empty stderr in all 531 calls (run again after the change below; 696 lines say that a block is cut); no block of an unknown type; every tool result printed names the flow of its call.
- Secret check on the staged diff: no match. Nothing from `logs/` is staged; no output of `show` on a real run is in the commit or in this report.

## Deviations
- A `Bash` call prints its command and, in a line `also: {…}`, the other fields of its input, so that nothing of a block is left out.
- A `tool_addition` block of a `system`-role message (F-007) is printed as the name of its tool, with and without `--full`, as the `tools` are named. It was the one block type of the recordings the first version did not know.
- The list has three columns the brief does not name: `chain`, `class`, `status`. Its `in` is the sum of the three input-side numbers.
- The readers of stored sessions and attempts are in `show` itself: those of `compare_replay` are inside that script, and changing other tools is out of scope.
- A refusal goes to stderr whole, the list of what can be shown included; stdout stays empty.
- A place a session did not reach is exit 0: it is an answer, not a refusal.
- A damaged verbatim attempt of before 2026-12-07 prints its request as well, since it is not the recorded one.
- `--full` and `--verbatim` without a flow number are refused; `--autonomous` on a flow of another chain is refused with the session's list.
- Changed after the task, on the owner's word of 2026-12-08, against the brief ("nothing cut"; what `--full` adds): the default view prints every section, `system`-role texts included, and cuts each block at 500 chars; `--full` only lifts that limit.

## Findings
None.

## Open questions
- Should `--full` print the definition of a `tool_addition` block, or is its name enough?
- Captured text goes to the terminal as it is, control sequences included. Say if they should be made visible instead.

## Suggestions
- Move `load_sessions` and `load_attempts` out of `compare_replay` into a module, so that `show` and `compare_replay` read stored replays with one code.
