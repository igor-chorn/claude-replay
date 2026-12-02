# Report 010 — Concept update: tools
Status: done — offline only: nothing was recorded and nothing was sent.

## Done
- `run_case`: `--auth` has no default (prints the two choices, exits before anything starts). `--model dev|confirm|<full id>`, default `dev`, resolved from `models.toml`; an alias is refused; the id goes to every step. Manifest: `model`, `model_role`, `auth_requested`; a run is invalid when asked and seen auth disagree, in either direction. `--list` prints the two models.
- `inventory`: the first three lines are auth (from the traffic, and what was asked), model asked, models seen in requests and responses. A difference is a problem. Old manifests load.
- `extract`: `index.json` has `format_version` 1 and per record `method`, `path`, `replay_headers`, `auth_kind`, `request_model`, `request_timestamp`, `message_sha256`; chains list their record numbers.
- `verify`: P1–T3 only. `verify.json` holds `index_sha256`. T1 builds the whole index again from the dump and compares every field, and the body, stream and message files.
- `replay`: only sends. Listing without `--record`/`--all`; `--all`, `--attempts`, `--max-requests` (20), `--adapt oauth-to-key` (one step, `drop-oauth-beta`), `--mutation`. Every refusal of point 5.
- `compare_replay`: the former `replay check`; rows `D1a`…`Ka` for adapted attempts; first line counts strict and adapted FAILs; result in `compare_replay.json`.
- Code that needs no mitmproxy moved to `tools/streams.py` and `tools/extracted.py`. HOWTO rewritten.

## Verified
- Tests: 277 pass offline (208 before); every case of the task's test list is covered.
- `grep` for the dump's file name and for mitmproxy in `tools/replay` and `tools/compare_replay`: no match. A subprocess test finds no mitmproxy module loaded after listing, sending and comparing. Every replay test runs on a run directory whose dump was deleted.
- All nine recordings on disk: `extract` and `verify` again, every row PASS (5, 5, 5, 8, 8, 17, 17, 17, 5 rows). Re-extract of a subscription recording: 25 of 25 files byte-identical, every old index key unchanged.
- `compare_replay` on `logs/20261130T145733Z-A1-A5`: 42 rows, all PASS (D1 15, D2 15, D3 5, D4 5, K 2); id, status, reason and details equal the rows task 009 stored.
- Secret check on the staged diff and this report: no match; nothing from `logs/` staged.

| `replay <run-dir>` | records | sendable as | stored attempts | `--all` | exit |
|---|---|---|---|---|---|
| key recording `20261130T145733Z-A1-A5` | 5 | strict, 5 of 5 | strict 15, mutation 2 | 5 requests | 0 |
| subscription recording `20261201T142726Z-A1-A5` | 5 | adapted (`--adapt oauth-to-key`), 5 of 5 | 0 | 5 requests | 0 |

## Deviations
- `--attempts N` sends the whole selection N times, pass after pass (1…5, 1…5), my reading of "repeats that".
- A batch also stops when no response comes or a 200 stream breaks off, not only at a non-200 answer.
- `replay` also refuses: a manifest that records an error; manifest and record naming different auth kinds; `--all` without exactly one main chain; `--mutation` with `--all`.
- An adapted mutation attempt gets the row `Ka.<mutation>.<record>.<attempt>`.
- A step that finds nothing to remove is stored with `removed: 0` and the request still goes.
- "Full model id" means `claude-` followed by lower-case segments, one of them starting with a digit.
- Manifest key `auth` (tasks 007–009) is now `auth_requested`; `inventory` reads both.
- The old `replay.json` of the key recording is left in place: findings F-048–F-055 name it as evidence.

## Findings
None: re-extracting showed nothing that earlier findings lack.

## Open questions
1. `inventory` flags every seen model that differs from the asked one. If Claude Code sends an auxiliary request to another model, or the response names a dated id, each recording will show a problem. Intended?
2. Should `compare_replay` refuse, like `replay`, when `verify` has not passed on the extract that is present? Now it checks only `format_version` and the sha256 of the message file.

## Suggestions
- For task 011: after step 1 an adapted request still differs from a key request by the beta value `extended-cache-ttl-2025-04-11` (F-044) and by `data_flow` in the body (F-042).
- No recording made so far has a model in its manifest; the listing and `inventory` show "not recorded".
