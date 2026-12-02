# Task 010 — Concept update: tools

Read `docs/DECISIONS.md` (section "2026-12-02 (concept update, owner's
decisions)") and, in `docs/PLAN.md`, the sections "Models", "Category gate",
"Pipeline", "Components", "Recording rules" and "Replay rules". Read
`CLAUDE.md` again: rules 5 and 8 changed. Report 009 is accepted.

## Goal

Bring the tools in line with the updated concept. Offline only: nothing is
recorded and nothing is sent in this task.

```
run_case  ->  extract  ->  verify  ->  replay  ->  compare_replay
```

## Changes

### 1. `run_case`: model and auth are always explicit

- `--model dev|confirm|<full id>`, default `dev`. `dev` and `confirm` are
  resolved from `models.toml` at the repository root (owned by the planning
  chat; do not edit). A value that is neither a role nor looks like a full
  model id is an error; an alias such as `haiku` is refused.
- The full id is passed as `--model` to every step, including resumed ones.
- `--auth subscription|key` is mandatory. No default; without it the tool
  prints the two choices and exits before anything starts.
- Manifest: `model` (full id), `model_role` (`dev`, `confirm` or null),
  `auth_requested`, and the auth kind seen in the traffic as before. If they
  disagree, the run is invalid, for either value of `--auth`.
- `--list` also prints the two models from `models.toml`.

### 2. `inventory`: auth and model first

The first lines of the output state: auth kind (`subscription` or `key`, from
the traffic), the model asked for (manifest) and the model(s) seen in the
inference requests and responses. A difference between asked and seen is
flagged as a problem. Old manifests without these fields still load.

### 3. `extract`: the JSON interface

- `index.json` gets `format_version` (start at 1) and, per record, everything
  `replay` and `compare_replay` need without the dump: file names, sha256 of
  the request body, method, path with query, the three replayable header
  values, auth kind, model, record number, chain, position, whether the
  recorded response is complete.
- Nothing in the content of the existing files changes; the body file stays
  byte-for-byte.

### 4. `verify`: consistency only, and a result that `replay` can trust

- `verify` keeps P1, P2, T1, T2, T3 and nothing else.
- Its result file records the sha256 of the `index.json` it judged. T1 keeps
  comparing the extract with the dump.

### 5. `replay`: only sends, only JSON

- No `check` action any more; `replay` is the former `replay send`.
- Reads `manifest.json`, `extract/index.json`, the body files and the verify
  result. It does not open `flows.mitm` and does not import mitmproxy. It
  must work on a run directory from which `flows.mitm` has been removed.
- Refuses to send when: the verify result is missing, has a FAIL, or names
  another `index.json` than the one present; the body file's sha256 differs
  from `index.json`; `format_version` is unknown.
- `replay <run-dir>` alone sends nothing: it lists the records it could send
  (record, chain, body size, model, auth kind of the recording, existing
  attempts) and the number of requests `--all` would make.
- `--record K` sends one. `--all` sends every record of the main chain in
  order. `--attempts N` (default 1) repeats the selection N times, record by
  record. Before sending, print how many requests will be made.
  `--max-requests M` refuses a selection that needs more than M; the default
  is 20, so a larger batch has to be asked for explicitly.
- Strict replay for a key recording, as before.
- `--adapt oauth-to-key`: required for a subscription recording, refused for
  a key recording. Step 1 only, as worded in the plan: drop the value
  `oauth-2025-04-20` from `anthropic-beta`; body unchanged. The attempt
  stores `adaptation` and the list of changes applied. Implement the
  adaptation as an ordered list of named steps so that a later step can be
  added; add none yourself.
- `--mutation` as before, last record of the main chain only.
- The first non-200 answer (other than 429/529) stops a batch.

### 6. `compare_replay`: new tool

- The former `replay check`, unchanged in what it computes: D1, D2, D3, D4, K
  as in the plan; reads only JSON; writes its result file; exit 1 on a FAIL.
- Adapted attempts get rows of their own, with ids `D1a.<record>.<attempt>`,
  `D2a…`, `D3a.<record>`, `D4a.<record>`, and are never mixed with strict
  attempts in D3 and D4. A FAIL in an `a` row is printed as FAIL but the
  header of the output says how many strict and how many adapted rows failed.
- With fewer than three attempts D3 and D4 behave as now (SKIP with the
  count, or the two-attempt rule).

### 7. HOWTO

Rewrite the affected parts of `docs/HOWTO.ru.md`: the five-stage pipeline and
which tool reads what; mandatory `--auth`; `--model` and `models.toml`;
`replay` listing, `--all`, `--attempts`, `--max-requests`, `--adapt`;
`compare_replay`; that `replay` needs a passed `verify`; that sending is
always with the key, whatever the recording used.

## Tests (offline)

- `run_case`: missing `--auth` exits before start; `--model` roles resolve;
  an alias is refused; the id reaches every step of a scenario; manifest
  fields; an invalid run when auth asked and seen disagree, both directions.
- `inventory`: the first lines; asked/seen model mismatch flagged.
- `replay`: runs with `flows.mitm` deleted; no import of mitmproxy (assert on
  `sys.modules` in a subprocess); each refusal listed in point 5; listing
  mode makes no request; `--all` order and count; `--attempts`;
  `--max-requests`; a batch stops at the first 400 and continues past nothing.
- Adaptation: a subscription recording without `--adapt` is refused; with it
  the request carries every recorded beta value except `oauth-2025-04-20`, in
  the recorded order, and the body sha256 equals the recorded one; `--adapt`
  on a key recording is refused; the attempt file names the adaptation.
- `compare_replay`: every case the former `replay check` tests covered, plus
  strict and adapted attempts of the same record kept apart.
- The existing recordings: `extract`, `verify`, and `compare_replay` on the
  key recording `logs/20261130T145733Z-A1-A5` give the same 42 rows, all
  PASS, as in report 009.

## Allowed API usage

None. Do not run `claude`, do not send a replay.

## Acceptance criteria

- All tests pass offline.
- `grep` finds no reader of `flows.mitm` and no mitmproxy import in
  `tools/replay` and `tools/compare_replay`.
- The 42 rows of report 009 are reproduced by `compare_replay`.
- `uv run tools/replay <run-dir>` on a subscription recording and on the key
  recording: the listing, included in the report as counts only.
- HOWTO updated. Secret check passes; nothing from `logs/` is committed.

## Record in docs/FINDINGS.md

Nothing is expected; this task observes no new traffic. If re-extracting an
old recording shows anything the earlier findings did not, record it.

## Out of scope

Any recording or sending (task 011: adapted-replay probe, then category A on
`dev` and `confirm`), new adaptation steps, new categories.
