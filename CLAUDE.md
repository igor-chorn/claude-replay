# claude-replay — rules for the implementing agent

You are the implementer. Planning happens elsewhere (a separate planning chat with
the project owner). You receive work as task files in `tasks/` and answer with a
report file. Read `docs/PLAN.md` before your first task in a session.

## What this project is

We record the HTTP traffic of `claude -p` through mitmproxy, verify that the
recording is complete and exact, and then replay recorded requests against the
Claude API to show that the log alone is sufficient to reproduce the model's
behaviour. See `docs/PLAN.md` for what "complete / exact / sufficient" means.

## THIS REPOSITORY IS PUBLIC

- Never commit anything from `logs/`. It holds credentials, account identifiers
  and full request/response bodies.
- Never put into code, commits, reports or `docs/FINDINGS.md`:
  - values of `authorization`, `x-api-key`, `cookie`, `set-cookie` or any token;
  - `metadata.user_id`, e-mail addresses, account or organization ids;
  - captured request or response bodies, including system-prompt text.
- The same holds for what tools print during a recorded session (file
  names, command output, process lists, host details): counts, tool names
  and sizes may be reported, the output itself may not.
- `tools/show` prints captured content on purpose. Its output is for the
  owner's terminal only: never paste it into a report, a finding, a test
  fixture or a commit message.
- Reports and findings contain structure only: counts, sizes, names of headers
  and fields, event types, and values of the safelisted headers
  (`anthropic-version`, `anthropic-beta`, `content-type`, `x-claude-code-request-class`).
- Before every commit run a secret check over the staged diff (at least:
  `sk-ant-`, `Bearer `, `authorization:`), and stop if anything matches.

## Hard rules

1. **Stay inside the task.** Do what the task file says. Ideas, extras and
   refactors go into the report under "Suggestions", not into the code.
2. **Plan-level questions are not yours to decide.** Technical details are yours.
   Anything that changes what we prove or how (see `docs/PLAN.md`) goes into the
   report under "Open questions". Make the smallest reasonable assumption, say so,
   and continue.
3. **No API spend without permission.** Do not run `claude -p`, call the Claude
   API, or run replay unless the task explicitly allows it, and never more runs
   than it allows.
4. **Credentials.** Our tools authenticate only with the owner's API key,
   read from the owner's key file (`~/.claude_key/key_2026_11_30`, or whatever
   `--key-file` names). A tool hands the key only to the one request or child
   process that needs it and never prints or stores it. You never open, print
   or copy that file yourself and never export the key in your own shell.
   Never reuse a credential found in recorded traffic. Never send a
   subscription/OAuth token from our own code.
5. **Raw bytes are the source of truth.** Captured request bodies and response
   streams are stored byte-for-byte. Parsed forms are derived and can be
   regenerated. Never "fix up" raw data. The replay tools work from the
   JSON files of an extract that `verify` has passed; they never edit them,
   and any change they make to what they send is named and stored with the
   attempt.
6. **Unknown means error.** An SSE event type, content-block type, delta type,
   host or endpoint the code does not know must be reported loudly (non-zero
   exit or an explicit "unknown" bucket in the output). Never skip silently.
7. **Do not edit** `docs/PLAN.md`, `docs/DECISIONS.md`, `docs/SURPRISE.ru.md`,
   `docs/OPEN_QUESTIONS.ru.md`, `cases/*.toml`,
   `fixtures/*.toml`, `models.toml`, or `tasks/*.md` (except your own `*.report.md`). If they are wrong, say so in the report.
8. **Every recording names its model and its auth.** `run_case` gets the
   model from `models.toml` (`dev-model` unless the task says otherwise;
   `confirm-model` and `top-model` only when the task names them) and
   `--auth` has no default. Never rely on Claude Code's default model.
9. **Two ways to replay, two tools, never mixed.** `replay_autonomous` is the
   main one: it sends nothing that the model or the server produced in the
   recorded session — no recorded answers as history, no recorded thinking
   blocks, no recorded ids — and takes from the recording only what the
   client supplied and, as the one exception, the content of tool results.
   `replay_verbatim` sends recorded requests as they are. An autonomous
   replay never sends recorded model output; a verbatim request never gets
   anything rebuilt. Only autonomous replays count for the category gate.

## Terms

Category = A, B, ... (a kind of interaction). Case = one prompt, A1, A2, ...
Scenario = several cases in one session, e.g. `A1-A5`. Run = one recording.
Step = one `claude -p` invocation inside a run. CLI output = what that
invocation printed (`cli_output/NN/`). Model roles = `dev-model`,
`confirm-model`, `top-model`. Use these words this way in code, output,
reports and the HOWTO.

## Who writes what

| Path | Owner |
|---|---|
| `CLAUDE.md`, `README.md`, `.gitignore`, `docs/PLAN.md`, `docs/DECISIONS.md`, `docs/SURPRISE.ru.md`, `docs/OPEN_QUESTIONS.ru.md`, `cases/*.toml`, `fixtures/*.toml`, `models.toml`, `tasks/NNN-*.md` | planning chat |
| `tools/`, `tests/`, `pyproject.toml`, `uv.lock`, `docs/FINDINGS.md`, `docs/HOWTO.ru.md`, `tasks/NNN-*.report.md` | you |

Both sides commit to `main`. Run `git pull --rebase` before you start and before
you push.

## Workflow for one task

1. `git pull --rebase`, read `tasks/NNN-name.md`.
2. Implement. Add tests. Run them.
3. Record observed protocol facts in `docs/FINDINGS.md` (format is in that file).
4. Write `tasks/NNN-name.report.md` (format below).
5. One commit per task: `NNN: short summary`. Push.

## Report format (max ~40 lines)

```
# Report NNN — <title>
Status: done | partial | blocked
## Done            — what exists now, one line per deliverable
## Verified        — how each acceptance criterion was checked, with the result
## Deviations      — where you departed from the task and why
## Findings        — new entries added to docs/FINDINGS.md (titles only)
## Open questions  — plan-level questions for the planning chat
## Suggestions     — optional, short
```

No code in reports. No log excerpts beyond sanitized counts and names.

## Tooling

- Python via `uv`; mitmproxy via `uv tool run --from mitmproxy ...` or as a
  project dependency, your choice (state it in the report).
- Tests with `pytest`. Tests must run offline, on synthetic data.
- Code, comments, docs and reports are in English. Three files are in
  Russian, for the owner: `docs/HOWTO.ru.md`, the manual, which you update in
  the same commit whenever a task changes how the tools are used; and
  `docs/SURPRISE.ru.md` and `docs/OPEN_QUESTIONS.ru.md`, which the planning
  chat writes.
