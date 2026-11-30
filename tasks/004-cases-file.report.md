# Report 004 — Cases file
Status: done

## Done
- `tools/cases.py`: loads and validates every `cases/*.toml` together; resolves a case id or a scenario name to its category and its cases in order.
- `tools/run_case <name>`: the name is a case id or a scenario name; positional prompts and `--case` are gone. `--prompt` (repeatable) makes an ad-hoc run whose run id ends in `adhoc`; it cannot be combined with a name. `--list` prints categories, cases (id, `looks_at`) and scenarios and starts nothing. `--cases-dir` exists for the tests.
- Manifest: `category`, `scenario`, `cases`, `prompts`, `cases_file`, `cases_file_sha256`, `adhoc`; each step record also carries its `case` id.
- `inventory` prints the new fields and prints the old free-text label for manifests written by tasks 001 and 002.
- `docs/HOWTO.ru.md`: new section on category, case, scenario and run, where they are defined, `--list`, and the new `run_case` commands.

## Verified
- Tests: 43 pass offline. Loader: the real `cases/A.toml` loads; 19 broken variants of a good file each give an error that starts with the file and the key (unknown key at every level, missing key, bad case id, category id not matching the file, bad prompt, scenario with one or an unknown case, scenario name equal to a case id), plus a scenario name reused in a second file and a duplicated case id. `run_case` with the fake `claude`: a scenario gives its prompts in order with `--resume` from the second on; a case gives one invocation; `--prompt` twice gives one ad-hoc session; an unknown name, a name with `--prompt`, no name at all and an invalid cases file all exit 2 before a run directory exists; the manifest holds the listed fields.
- `uv run tools/run_case --list` prints A1–A5 and the scenarios A1-A2 and A1-A5.
- `grep group` over `tools/`, `tests/`, `docs/HOWTO.ru.md`: no match. No command passes prompt text positionally.
- `inventory` on the task 002 recording: exit 0.
- No API usage. Secret check on the staged diff: no match; nothing from `logs/` staged.

## Deviations
- The per-invocation records in the manifest and the directory `steps/NN/` keep the word "step" (one `claude -p` invocation inside a run). Renaming them would break reading the recordings of tasks 001 and 002; "case" now always means one prompt and "scenario" the sequence.
- Assumptions about the file format where the task was silent: every shown key is required (`title`, `looks_at` included); a category id is capital letters and equals the file name; the cases files are validated on every call, including `--prompt` and `--list`.
- `cases_file` is the file that defines the named case or scenario. A scenario may take cases from another category's file; that file is not hashed in the manifest.

## Findings
None (no recording was made).

## Open questions
1. A scenario that spans categories is recorded under the category of the file that defines it, and only that file's sha256 is stored. Should the manifest list every cases file that contributed a prompt?

## Suggestions
- The two task 001 recordings are no longer in `logs/` on this machine (removed outside these tasks). FINDINGS entries F-001 to F-014 still cite them as evidence; F-012 cannot be re-checked without recording inside the repository again.
