# Task 019 — `tools/show`: read a run as a conversation

Read `docs/DECISIONS.md` (section "2026-12-08 (tools/show)"), the row for
`tools/show` in the plan's "Components", and the new line on `tools/show` in
`CLAUDE.md` under "THIS REPOSITORY IS PUBLIC". Report 018 is accepted; its
open question is answered in the decisions.

Offline only: nothing is recorded and nothing is sent.

## Goal

The owner wants to read what happened in a run — what was asked, which
command the model ran, what the command printed, what the model answered —
in a compact form on the terminal, without mitmweb and without opening JSON
files. For the recording and for its replays.

## Sources

Only the JSON files made from the traffic: `manifest.json`, `extract/`
(format 4) and what the replay tools stored under `replay_autonomous/` and
`replay_verbatim/` (and the older `session/`, `replay/`). Never
`cli_output/`, never `flows.mitm`. No `verify` gate: the tool works on a
recording that failed `verify` and says in one line when that is the case.
A missing or older-format extract is refused with the hint to run `extract`.

## What it shows

```
show <run-dir>                         the recording
show <run-dir> --autonomous [N]        session N of the autonomous replay (default: the last)
show <run-dir> --verbatim [--record K] the verbatim attempts (default: every record that has one)
common: --step S   --full   --lines L
```

**The recording.** A head line (run id, auth kind, model, steps, records),
then the main chain in order, step by step and record by record. For each
record one line of facts — record number, kind (`create`, `continue`), input
and output tokens, stop reason — and under it what that record adds to the
conversation:

- `PROMPT` — the prompt of the step, from the new content of a `create`
  request. Other new content (context blocks, `system`-role messages) is
  counted in one line, not printed, unless `--full`.
- `RESULT` — each `tool_result` of a `continue` request (and of a `create`
  request's new content, if any): its lines, with `error` when `is_error`.
- `CALL` — each `tool_use` of the response: tool name and input; for `Bash`
  the command on one line, for other tools the input as compact JSON.
- `ANSWER` — the text of the response.
- A thinking block is one line: that it is there and how long its text and
  signature are.

What a later `create` request repeats as history is not printed again.

**An autonomous session.** The same layout, built from the requests the
session sent and the responses it got. Every item says where it comes from:
prompts and tool results from the recording, calls and answers from the
replay. Under a `CALL` whose input differs from the recorded call at the same
place, one more line shows the recorded input. Each step ends with its
outcome (follows, ended early, diverged, not reached, stopped), and each
record line carries the replay's token totals and the recorded ones.

**Verbatim attempts.** Per record and attempt: status, and for an accepted
one the `CALL` and `ANSWER` of the response, with the recorded ones beside
them when they differ; for a rejected one the error type and message.

**Compact by default.** A `RESULT` or `ANSWER` longer than `--lines L`
(default 12) is cut after L lines with "… N more lines". `--full` cuts
nothing and prints the context blocks and `system`-role messages too.
`--step S` limits the output to one step. Long single lines are cut at the
terminal width unless `--full`. Plain text, no colour codes when the output
is not a terminal.

## Rules

- The output is captured content. It goes to the owner's terminal and nowhere
  else: not into the report, not into findings, not into test fixtures. Tests
  use synthetic runs with invented texts.
- The tool writes no file, so it prints no "created" line.
- Unknown block types are named in the output, not skipped (rule 6).
- It shares the reading code of the other tools; it does not parse the stream
  again when an assembled message is stored.

## Tests (offline, synthetic)

- A recording with a plain step and a step with a tool loop (two tool calls
  in one response, an error result, a thinking block): every kind of item is
  printed once, in order; history is not repeated; `--step`, `--lines`,
  `--full`.
- A recording that fails `verify`: shown, with the line that says so.
- An autonomous session whose call differs from the recorded one: both
  inputs shown, sources marked; a diverged session: the outcome line and the
  steps not reached.
- A subscription recording's session (adapted): shown the same way.
- Verbatim attempts: an accepted one, a rejected `continue` record.
- Refusals: no extract; extract of an older format; `--autonomous N` that
  does not exist.
- The tool opens nothing under `cli_output/` or `steps/` and not
  `flows.mitm` (assert on the files opened).

## Allowed API usage

None.

## Acceptance criteria

- All tests pass offline.
- `show` runs without error on every recording under `logs/`, and with
  `--autonomous` and `--verbatim` on every run that has such replays. In the
  report: the number of runs, and per view the number of lines printed for
  one run — numbers only.
- HOWTO: a section on `show` with the commands above and what each item
  means, with an invented example, not a captured one.
- Secret check passes; nothing from `logs/` is committed; no output of `show`
  on a real run appears anywhere in the commit.

## Record in docs/FINDINGS.md

Nothing is expected.

## Out of scope

Comparing two recordings side by side, colours or a pager, writing the
transcript to a file, reading the CLI output, changes to the other tools.
