# Task 018 — Two replay tools, fewer options, names

Read `docs/DECISIONS.md` (section "2026-12-07") and, in `docs/PLAN.md`:
"Models", "Pipeline", "Components", and in "Replay rules" the items from
"Both replay tools read only" to "Every tool says first where its output
goes", and the item on the one damage left. `CLAUDE.md` rules 8 and 9 and
the terms changed. The owner's proposals at the end of report 017 are all
accepted, with one name changed (`cli_output/`, not `agent_output/`).

`models.toml` already has the new role names, so `run_case` does not resolve
a role until item 3 is done.

Offline only: nothing is recorded and nothing is sent in this task.

## Changes

### 1. `replay` becomes `replay_autonomous` and `replay_verbatim`

`tools/replay` goes away, with no wrapper left behind. What the two share —
reading the extract, the `verify` gate and `--force`, the key, sending one
request and storing the attempt, the adaptation of a subscription recording,
the first line of output — moves into a module. Options, as the plan words
them:

```
replay_autonomous <run-dir> [--damaged] [--attempts N]
replay_verbatim   <run-dir> [--record K] [--attempts N]
both:  --force  --key-file F  --max-requests M  --list
```

- `replay_autonomous <run-dir>` runs one session. `--damaged` sends the first
  request of the session with `halve-system-message` applied, and that
  request only.
- `replay_verbatim <run-dir>` sends every `create` record of the main chain
  in order and says how many `continue` records it left out.
  `--record K` sends that one record, whatever its kind; a rejected
  `continue` record is a result and exits 0.
- `--list` prints what would be sent — records with kind, size, model, auth
  kind of the recording, existing attempts or sessions, and the number of
  requests — and sends nothing. Without `--list` the tool sends; before the
  first request it prints how many it is about to make.
- `--max-requests` defaults to 200.
- Removed: `--all`, `--adapt`, `--mutation`, `--busy-wait`, `--timeout`.
  A subscription recording is adapted without a flag; the first lines say so
  and name the change. The two waits are constants. `--base-url` stays for
  the tests but is not shown in the help.
- Verbatim requests are no longer damaged: `drop-last-exchange` and the
  verbatim use of `halve-system-message` are removed from the sending side.
  `compare_replay` keeps reading the stored K rows of earlier runs.
- Exit codes and the stored files stay as they are, apart from what the
  removed options stored.

### 2. Names in a run directory and in an extract

- `run_case` writes the CLI output of step NN to `cli_output/NN/` instead of
  `steps/NN/`. Every reader takes `cli_output/` and, for recordings made
  before, `steps/`; a run directory holding both is an error. Stored
  recordings are not renamed.
- `NNN.response.events.jsonl` becomes `NNN.response.sse.jsonl`.
  `format_version` 4; an older extract is refused with the hint to run
  `extract` again. Make every stored extract under `logs/` again and verify
  it. The owner's `my-logs/` is the owner's to redo.

### 3. Model roles

- `models.toml` now holds `dev-model`, `confirm-model` and `top-model`.
  `run_case --model` takes one of the three or a full model id; default
  `dev-model`. `dev` and `confirm` are no longer accepted, with an error that
  names the new roles.
- Manifest: `model_role` holds the new names. Manifests written before,
  with `dev` or `confirm`, are read as the same two roles.
- `run_case --list` prints the three roles; `inventory` prints the role as
  the manifest gives it, in the new spelling.
- `top-model` is never a default and is never used unless a task or the
  owner names it.

### 4. Small things

- `extract`'s line per flow: a space between the unit and the encoding,
  `response=1234 B (gzip)`; and a test that pins the line.
- The words in code, output, tests, the HOWTO and new reports: "step" for one
  invocation, "CLI output" for what it printed, the three role names, the two
  tool names. "session replay", "literal replay", `--session` and
  `replay --…` do not appear in the tools' output or in the HOWTO any more.

### 5. HOWTO

`docs/HOWTO.ru.md`: the pipeline with the two tools; each tool's options
after this task, with nothing that was removed; `cli_output/`;
`NNN.response.sse.jsonl`; the three model roles and what `top-model` is for;
that a subscription recording needs no flag to be replayed; `--list`.

## Tests (offline)

- Every case the tests of `replay` covered is covered by the tests of one of
  the two tools or of the shared module; say in the report how many moved and
  whether any was dropped with its option.
- `replay_verbatim` without `--record`: only `create` records go out, the
  count of `continue` records left out is printed; `--record K` on a
  `continue` record sends it.
- `--list` makes no request, in both tools. `--max-requests` default.
- A subscription recording: adapted without a flag, the first lines say so,
  rows keep their `a`.
- `--damaged`: one request, damaged as before; not an option of
  `replay_verbatim`.
- `cli_output/` and `steps/` both read; both present is an error.
- Roles: the three resolve; `dev` and `confirm` are refused by `run_case`;
  an old manifest is read.
- Format 4; a format 3 extract is refused.

## Allowed API usage

None.

## Acceptance criteria

- All tests pass offline.
- Every recording under `logs/` extracts and passes `verify` with the rows
  and rule counts it had.
- `compare_replay` on every run that has replays gives the rows it gave
  after task 017: same ids, same results.
- The builder check of F-080 still gives back every recorded request byte
  for byte.
- `--list` of both tools on one key recording and one subscription
  recording, in the report as counts only.
- Nothing in `tools/`, `tests/` or the HOWTO refers to `tools/replay`,
  `--session`, `--all`, `--adapt`, `--mutation`, `steps/` as the place of new
  output, `events.jsonl`, or the roles `dev` and `confirm` — except where old
  recordings are read, and say where that is.
- Secret check passes; nothing from `logs/` is committed.

## Record in docs/FINDINGS.md

Nothing is expected; no new traffic is observed.

## Out of scope

Any recording or sending, a run on `top-model`, a new category, renaming
stored recordings on disk, splitting `compare_replay`.
