# Task 020 — `show`: the increment by default, `--history`, `--cut N`

Read `docs/DECISIONS.md` (section "2026-12-09") and the row for `tools/show`
in the plan's "Components". Report 019 is accepted, with the change the owner
asked for after the task; its two open questions and its suggestion are
answered in the decisions.

Offline only: nothing is recorded and nothing is sent.

## Goal

Two options, two axes, four views:

|  | cut (default, 500 chars a block) | not cut |
|---|---|---|
| **the increment** (default) | `show <dir> 47` | `show <dir> 47 --cut 0` |
| **the whole packet** | `show <dir> 47 --history` | `show <dir> 47 --history --cut 0` |

`--full` goes away; `--cut 0` says the same.

## The increment

What a packet has that the packet before it in the same chain did not have.

- **`messages`.** A later `create` request starts with the conversation that
  the log predicts for it — the same prediction `verify` makes for T2, with
  its rules, taken from the shared code. Those messages are not printed; one
  line stands for them and says how many they are and what they are made of,
  for example `history: 4 messages = request of flow 21 + its answer` (after
  a tool loop: the flows whose requests and answers add up to it). The new
  messages after them are printed as now.
- **`system` and `tools`.** Compared with the previous `create` request of
  the chain. Unchanged: one line, `unchanged since flow 21`. Changed: printed.
  The billing line, which is new in every request, is always its one line.
- **`thread`** is always printed; it is one line.
- **The first request of a chain** and a **`continue` request** have no
  history: everything in them is printed, as now. A `continue` request says
  in its `messages` line that it carries no history.
- **The response** is always printed whole (subject to the cut).

## The guard

The increment view must never hide a history that was rewritten. If the
start of the request is not what the log predicts — the prefix stops early,
or a difference is left that no rule covers — `show` says so in one line
(`history differs from the log at messages[k]`, and which flow the
prediction came from) and prints the whole packet, as with `--history`.
The same when the packet before it is missing from the extract. `show` makes
this check itself for the packet it shows; it does not need `verify` to have
run or passed.

## `--history`

The whole packet, as the tool prints it today: every section, every message.

## `--cut N`

At most N characters of each block, in every place a block stands, with the
note of how much is left out, as now. Default 500. `--cut 0`: nothing is cut.
A negative or non-numeric value is refused.

## Replays

- `--autonomous [N]`: the same two axes. The increment is taken against the
  session's own previous request, and the history line names the places of
  the session. The guard applies to the session's own requests and
  responses.
- `--verbatim [K]`: only a response is printed, so `--history` has nothing to
  add; it is accepted and changes nothing. `--cut` applies.
- The list (no flow number) takes neither option; with one it is refused, as
  `--full` was.

## Small things (from report 019)

- **Control characters are made visible.** Captured text must not be able to
  drive the terminal: every control character except newline and tab is
  printed in a visible form (an escape notation, your choice), in all views.
- **`tool_addition`**: the definition is printed, under the cut like any
  block; its name stays in the line above it.
- **One reader for stored replays**: move the loading of sessions and
  attempts out of `compare_replay` into a module, and let `show` and
  `compare_replay` both use it. `compare_replay` must give the same rows as
  before.

## Tests (offline, synthetic)

- The four views differ only as the table says: the increment and the whole
  packet differ only in history and unchanged sections; cut and not cut
  differ only in the length of blocks.
- History line: a later `create` after a plain step, and after a tool loop
  (several flows named); `continue`; first request.
- `system` and `tools`: unchanged and changed; the billing line.
- The guard: a message of the history altered, a message dropped, a message
  added in the middle, the previous packet missing — each time the line that
  says where, and the whole packet printed.
- `--cut 0`, `--cut 40`, a bad value; `--full` refused with the hint.
- `--autonomous` in the four views; `--verbatim` with `--history`.
- Control characters: an escape sequence in a tool result does not reach
  stdout as such.
- `compare_replay`: unchanged rows on the synthetic runs.

## Allowed API usage

None.

## Acceptance criteria

- All tests pass offline.
- `show` in the four views on every packet of every recording under `logs/`,
  and on every stored session: exit 0. In the report, numbers only: packets
  shown; in how many the history line stood for how many messages in total;
  in how many the guard printed the whole packet instead (expected: none on a
  recording that passes `verify`; if there is one, say which check it
  disagrees with, by structure).
- `compare_replay` on the 9 runs with replays: the same rows as after task
  018.
- HOWTO: the section on `show` rewritten for the two options, with the table
  above and an invented example of an increment.
- Secret check passes; nothing from `logs/` is committed; no output of `show`
  on a real run appears anywhere in the commit or the report.

## Record in docs/FINDINGS.md

Only if the guard triggers on a real recording.

## Out of scope

Cutting by lines, colours or a pager, flows that are not requests to the
model, comparing two packets, any change to what `verify` judges.
