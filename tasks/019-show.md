# Task 019 — `tools/show`: look at one packet

Read `docs/DECISIONS.md` (section "2026-12-08 (tools/show)"), the row for
`tools/show` in the plan's "Components", and the line on `tools/show` in
`CLAUDE.md` under "THIS REPOSITORY IS PUBLIC". Report 018 is accepted; its
open question is answered in the decisions.

This brief replaces an earlier one of the same number, which described a view
by scenario. The owner wants a view by packet.

Offline only: nothing is recorded and nothing is sent.

## Goal

The owner wants to see what one request to the model carried and what came
back, on the terminal, without mitmweb and without opening JSON files. A
packet is named by its flow number, the number `inventory` and `extract`
print and the file names in `extract/` carry.

## Sources

Only the JSON files made from the traffic: `manifest.json`, `extract/`
(format 4), and what the replay tools stored. Never `cli_output/`, never
`flows.mitm`. No `verify` gate. A missing or older-format extract is refused
with the hint to run `extract`.

## Commands

```
show <run-dir>                         list of packets
show <run-dir> <flow>                  one packet of the recording
show <run-dir> <flow> --full           the same, with what is left out by default
show <run-dir> [<flow>] --autonomous [N]   the same two views for session N of the
                                           autonomous replay (default: the last)
show <run-dir> <flow> --verbatim [K]   the answer to verbatim attempt K for that
                                       flow (default: the last)
```

### The list

One line per inference flow of the extract, every chain, in order of the
flows: flow number, record, step and case, kind (`create`, `continue`), size
of the request, stop reason, input and output tokens. With `--autonomous`:
one line per request the session sent, named by the flow whose place in the
script it took, with the step outcomes at the end.

### One packet

The layout the owner asked for; an invented example:

```
REQUEST  2,412 B
  messages  2
    [0] user       tool_result · answers Bash call of flow 45 · 6 lines, 512 B
                   USER    PID %CPU %MEM    VSZ   RSS COMMAND
                   demo   2114  1.2  6.8 3912340 551204 browser
                   demo   1873  0.4  3.1 1204880 251332 shell
    [1] system     text, 49 chars · cache marker

RESPONSE  200 · stop: end_turn · in 2 / 318 / 21,990 · out 240
    [0] text       Here are the five processes using the most memory:
                   1. browser — 6.8 %
                   2. shell — 3.1 %
```

- `REQUEST` and the size of the body, then `messages` and their number, then
  **every** message of the request in order, the history of a later full
  request included. For each: its index, its role, and its blocks.
- Blocks of `user` and `assistant` messages are printed whole, never cut:
  a text; a `tool_use` as tool name and input (for `Bash` the command, for
  other tools the input as JSON); a `tool_result` with the flow whose
  response made the call it answers, its number of lines and bytes, `error`
  when `is_error`, and its whole content. A string content is one text.
- A thinking block is one line: the length of its text and of its signature;
  its text below when it has one. The signature is never printed.
- A `system`-role message is one line by default: text, its length, and
  `cache marker` when it carries one. `cache marker` is shown on any block
  that has it.
- `RESPONSE`: the status, the stop reason, the three input-side numbers
  (input / cache creation / cache read), the output tokens; then the blocks
  of the answer, whole. A rejected or incomplete response: the status, the
  error type and message.
- Nothing else by default: no head line, no path, no `system`, `tools` or
  `thread` lines.

`--full` adds what is left out: the `system` blocks with their texts, the
names of the `tools`, the `thread` field, and the texts of the `system`-role
messages.

There is no cutting of long output and no option for it; that is left for
later.

### Replays

- `--autonomous [N]`: the packet the session sent at the place of that flow
  and the answer it got, in the same layout. If the session never reached
  that place, say so and which outcome ended it.
- `--verbatim [K]`: the request is the recorded one, so only the `RESPONSE`
  part of the attempt is printed.

### A flow that is not in the extract

`show <run-dir> <flow>` for a flow that is not an inference flow, or does not
exist: one line saying so (the class is not known to this tool, since it does
not read the dump) and the list of flows it can show. Exit 2.

## Rules

- The output is captured content. It goes to the owner's terminal and nowhere
  else: not into the report, not into findings, not into test fixtures. Tests
  use synthetic runs with invented texts.
- The tool writes no file, so it prints no "created" line.
- An unknown block type is printed with its name and its JSON, not skipped.
- It shares the reading code of the other tools.

## Tests (offline, synthetic)

- The list: every inference flow once, chains of other classes included.
- A first `create` packet, a later `create` packet with history (every
  message printed, in order), a `continue` packet with two tool results (the
  flow each answers), an error result, a thinking block with and without
  text, a response with two tool calls, a non-`Bash` tool.
- Nothing is cut: a tool result of 500 lines is printed in 500 lines.
- `--full` prints the `system` texts, the tool names, `thread`, and the
  `system`-role texts; without it none of them appears.
- `--autonomous`: list and packet; a place the session did not reach.
  `--verbatim`: an accepted attempt and a rejected one.
- A recording that fails `verify` is shown. Refusals: no extract, an older
  format, an unknown flow, a session or attempt that does not exist.
- The tool opens nothing under `cli_output/` or `steps/` and not `flows.mitm`.

## Allowed API usage

None.

## Acceptance criteria

- All tests pass offline.
- `show` runs without error on every recording under `logs/`: the list, and
  every flow of the list; with `--autonomous` and `--verbatim` wherever such
  replays are stored. In the report: numbers of runs and packets only.
- HOWTO: a section on `show` with the commands above and what each line
  means, with an invented example.
- Secret check passes; nothing from `logs/` is committed; no output of `show`
  on a real run appears anywhere in the commit or the report.

## Record in docs/FINDINGS.md

Nothing is expected.

## Out of scope

A view by scenario, cutting long output, colours or a pager, flows that are
not requests to the model, comparing two packets, changes to other tools.
