# Report 011 — Category A on `dev` and `confirm`; adapted-replay probe
Status: done — all three parts ran to their end. One K mutation does not apply on `dev` (below).
Tables: `tasks/011-category-a-dev-confirm.tables.md`.

## Done
- Part 0: `inventory` flags only a `main` request with another model, or a response to one that names neither the asked id nor that id with a date suffix; other classes are listed. `compare_replay` refuses an extract that `verify` has not passed, on `replay`'s conditions.
- Part 1 (subscription, `dev`): recorded; `verify` 17 rows PASS; probe of record 1 answered 200, so `--all` followed. **6 of 6 adapted replays accepted.**
- Part 2 (key, `dev`): recorded; `verify` 17 rows PASS; 15 strict replays; `halve-system-message` sent; `drop-last-exchange` refused by the tool, nothing sent.
- Part 3 (key, `confirm`): recorded; `verify` 17 rows PASS; 5 strict replays.
- Spent: 3 recordings of 3 (no extra one), 27 replay requests of 30 (6 / 16 / 5), no 429 or 529, no repeat. By the CLI's count the two key recordings cost 0.012 and 0.184 USD.

## Verified
- Tests: 286 pass offline. The nine old recordings pass `verify`; the old key recording still gives the 42 rows.
- `inventory`, all three: no problem; model asked equals the model in 5 of 5 requests and responses (`claude-haiku-5-5`, `claude-sonnet-5-5`), class `main` only.
- `compare_replay`: Part 1 adapted 22 rows — D1a 6 PASS, D2a 6 PASS, D3a.1 PASS, **D4a.1 FAIL**, 8 SKIP. Part 2 strict 41 rows, all PASS (D1 15, D2 15, D3 5, D4 5, K 1). Part 3 strict 20 rows — D1 5 PASS, D2 5 PASS, D3 and D4 SKIP.
- Recording age at replay: 29–70 s. Secret check on the staged diff, this report and the tables file: no match; nothing from `logs/` staged. HOWTO updated.

## Deviations
- None from the order of the parts. The installed Claude Code is 2.1.333 (2.1.332 in tasks 003–009).

## Findings
F-056 model ids as asked, one `main` request per step · F-057 request shape per model · F-058 system-role message with every prompt on haiku · F-059 thinking, echoed only in the haiku key recording · F-060 usage per request · F-061 subscription vs key request of one model · F-062 adapted replay accepted, 6 of 6, totals equal · F-063 strict replay on `dev` · F-064 strict replay on `confirm`

## Open questions
1. `drop-last-exchange` does not apply to record 5 on haiku: a system-role message stands between the last user message and the last answer in every step (F-058), and the rule demands that the two be adjacent. Proposed wording: remove the last `assistant` message and everything back to and including the last `user` message before it. Does the gate need this second mutation?
2. D4a.1 fails by the rule's own arithmetic: two replays gave the identical 147-character answer to "A1", so half the lowest replay pair is 0.500 and the original's 0.462 is below it. With two replays (a) is that sharp. Is a FAIL there what the plan wants? It concerns adapted rows only; no strict record has two attempts.
3. The adapted request was accepted with `extended-cache-ttl-2025-04-11`, `data_flow` and the 1-hour cache markers left in (F-061, F-062). Is step 1 then the whole adaptation?

## Suggestions
- `confirm` never replays an echoed thinking block: its only one is in the last response (F-059). `dev` does, in records 3–5.

## Category gate
- `dev` run, full matrix: **met except for K** — key recording, `verify` all PASS, 15 strict replays, `compare_replay` all PASS; of the two K mutations one passed and one does not apply (question 1).
- `confirm` run, short matrix: **met** — key recording, `verify` all PASS, every record replayed once, D1 and D2 PASS, D3 and D4 SKIP for want of attempts.
