# Task 013 — Category C: exploration

Read `docs/DECISIONS.md` (section "2026-12-02 (after report 012; category C
opened)") and, in `docs/PLAN.md`, "Scope now: category C" and row D3 of the
checks table. Read `CLAUDE.md` again: a rule about tool output was added.
Report 012 is accepted; category A is closed.

`cases/C.toml` and `fixtures/C.toml` are already in the repository. They use
keys the loader does not know yet, so `run_case --list` fails until Part A is
done.

## Goal

Record the five cases of category C, one by one and then as one scenario,
and report what the tools of category A make of them. No replay. This task
finds out; it does not make the recordings pass.

## Part A — cases file, fixture, step limit (offline)

- `[category]` may carry `fixture` (a name: `fixtures/<name>.toml`) and
  `claude_args` (a list of strings). Both apply to every run of a case or
  scenario of that category. A scenario whose cases come from categories with
  different values is an error.
- `claude_args` are appended to every `claude` step. A flag that `run_case`
  sets itself (`-p`, `--output-format`, `--verbose`, `--resume`, `--model`,
  `--safe-mode` and the like) is refused in `claude_args`.
- Fixture file: a list `[[files]]` of `path` (relative, no `..`, no absolute
  path) and `size`. Before the first step `run_case` creates each file in the
  scratch directory with exactly that many bytes of `x`. Unknown keys are an
  error.
- After the fixture is made and after every step, store a listing of the
  scratch directory (relative path, size, for regular files) in the run
  directory. It stays in `logs/`.
- A step that runs longer than a limit is ended and the run is invalid.
  `--step-timeout SECONDS`, default 300.
- Manifest: `claude_args`, the fixture name and the sha256 of its file, the
  step timeout.
- Tests for all of this, offline with the fake `claude`.

## Part B — recordings

All with `--auth subscription --model dev`, profile `clean`:

1. `run_case C1`, `C2`, `C3`, `C4`, `C5` — five runs.
2. `run_case C1-C5` — one run.

For each run: `extract`, `verify`, `inventory`.

**Do not make `verify` pass.** It was written for plain dialogue. Where it
fails or raises an error on a category C run:

- If the cause is a name missing from a known-type list (a block, delta, SSE
  event, request role, CLI event or endpoint class), you may add the name,
  with a finding that says where it was seen. Nothing else.
- Any other FAIL stays. Describe it by structure (check, JSON path, kind,
  block type, lengths, counts) and propose a rule under "Open questions".
- If `extract` cannot place a record in a step or a chain, say what the
  record is (request class, model, sizes) and leave it as an error.

## Allowed API usage

At most 8 recordings in total: the six above and two repeats for runs that
were invalid for a reason you can name. Subscription login only. No replay,
and the key file is not used at all in this task.

## Acceptance criteria

- Part A: tests pass offline; `run_case --list` shows categories A and C; the
  category A recordings still pass `verify`.
- Six recordings exist; each step ended by itself within the limit, or the
  report says which did not.
- For each recording the report gives the `verify` rows as id and result, and
  for every FAIL its structural description. Use
  `tasks/013-category-c-exploration.tables.md` for the tables.
- Nothing a tool printed during the sessions appears in the report, the
  tables or the findings: no file names beyond those of the fixture, no
  command output, no process names, no host details.
- HOWTO updated. Secret check passes; nothing from `logs/` is committed.

## Record in docs/FINDINGS.md

**The loop**

- Inference requests per step, per case; request classes and models. Is
  there any inference request that is not `main` (for example a small request
  about a shell command)? What does it carry?
- `stop_reason` values; the block types of each response; how many tool calls
  in one response.
- Which tools were called, how often, per case (names only), and the keys of
  their inputs.

**How a tool result travels**

- The shape of the request after a tool call: roles and block types of the
  new tail; keys of a `tool_result` block; whether its content is a string or
  blocks; `is_error`; where the `cache_control` marker sits.
- Is the echoed assistant message with `tool_use` equal to the one assembled
  from the stream (input compared as parsed JSON)?
- Which rules R0, R2–R5 apply inside a step, and how often. Is there a
  difference they do not cover?

**CLI output against the log**

- The CLI event types and subtypes of a step with tools. Do `user` events
  carry the tool results, and does their content equal the `tool_result` in
  the next request (compare by sha256)?
- P2 with several messages per step: ids both ways, and `result.usage`
  against the summed final usage. Does `num_turns` relate to the number of
  requests?
- Does the `result` event report permission denials? Was any tool call
  refused although the tools were allowed?
- Does `--allowedTools` work together with `--safe-mode`?

**Outcome**

- From the stored listings only: did C3 leave `test/hello.txt` (size)? Did
  any case create, change or remove another file in the scratch directory?
- Usage per request and growth over a step; cost reported by the CLI.
- In scenario `C1-C5`: how a tool exchange of an earlier step appears in the
  requests of later steps (kept as it was, or changed).

## Out of scope

Replay and anything with the key, new T2 rules, the mutation
`truncate-tool-result`, `confirm`, other categories.
