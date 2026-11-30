# Task 004 — Cases file

Read `docs/DECISIONS.md` (section "2026-11-30 (after report 002)") and the
"Terms" section of `docs/PLAN.md` first. Report 002 is accepted; its two open
questions are answered in that section of `docs/DECISIONS.md`.

This task does not depend on task 003 and may be done before or after it.

## Goal

`run_case` takes the name of a case or a scenario and reads the prompt text
from `cases/<category>.toml`. Prompt text is no longer typed on the command
line for anything that counts as evidence.

## Terms (use them exactly)

- **Category** — A, B, ...
- **Case** — one prompt: A1, A2, ...
- **Scenario** — several cases in one session, e.g. `A1-A5`.
- **Run** — one recording.

Where code, output, manifest keys, tests or the HOWTO say "group", "step
list" or use "case" for a sequence, rename.

## The file format

`cases/A.toml` is already in the repository and is owned by the planning chat;
do not edit it. One file per category:

```toml
[category]
id = "A"
title = "Plain dialogue, no tools"

[cases.A1]
prompt = "Say hello."
looks_at = "shortest possible exchange"

[scenarios.A1-A5]
cases = ["A1", "A2", "A3", "A4", "A5"]
```

Validation, all files in `cases/` together, before anything is started:

- only the keys shown above are allowed; any other key is an error;
- a case id is the category id followed by a positive integer, and the file
  it is in has that category id;
- `prompt` is a non-empty string without leading or trailing whitespace;
- a scenario lists at least two cases, all of which exist (they may come from
  another category's file);
- case ids and scenario names are unique across all files, and a scenario
  name never equals a case id.

An error names the file and the key and exits non-zero. No mitmdump, no
`claude`, no run directory.

## Changes

1. **`run_case <name>`** — `<name>` is a case id (one-case session) or a
   scenario name. The positional prompts and `--case` go away.
2. **`run_case --prompt "..." [--prompt "..."]`** — ad-hoc run for trying
   things out; several `--prompt` make one session. Cannot be combined with a
   name. The run id ends in `adhoc`.
3. **`run_case --list`** — prints categories, cases (id, `looks_at`) and
   scenarios; starts nothing.
4. **Run id** — timestamp plus the case id or scenario name.
5. **Manifest** — `category`, `scenario` (name, or null for a single case),
   `cases` (ids in order), `prompts` (the resolved texts in order),
   `cases_file` and its sha256, `adhoc` (true/false). For an ad-hoc run
   `category`, `scenario` and `cases` are null.
6. **`inventory`** shows the new manifest fields and still reads the
   recordings made by tasks 001 and 002.
7. **`docs/HOWTO.ru.md`** — a short section explaining category, case and
   scenario (категория, кейс, сценарий), where they are defined, and the new
   commands. Replace every command that passes prompt text positionally.

## Tests (offline, synthetic)

- Loader: the real `cases/A.toml` loads; each validation rule above has a
  test that breaks it and gets an error naming the file and the key.
- `run_case` with the fake `claude`: a case name gives one invocation with
  that prompt; a scenario gives the prompts in order with `--resume` from the
  second on; an unknown name, and a name combined with `--prompt`, fail before
  anything starts; the manifest holds the fields listed above.
- `--list` output contains every case id and scenario name of the file.

## Allowed API usage

None. Do not run `claude` in this task.

## Acceptance criteria

- All tests pass offline.
- `uv run tools/run_case --list` prints A1–A5 and the two scenarios.
- No tool takes evidence prompts from the command line; "group" does not
  appear in `tools/`, `tests/` or `docs/HOWTO.ru.md`.
- `inventory` exits 0 on the task 002 recording, as before.
- Secret check passes; nothing from `logs/` is committed.

## Out of scope

Per-scenario options such as extra `claude` flags, recording any scenario,
`extract`, `verify`, categories other than A.
