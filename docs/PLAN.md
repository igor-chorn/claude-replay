# Plan

Owner of this file: planning chat. Last updated: 2026-11-30 (after report 008).

## Goal

Show that our recording of `claude -p` traffic is correct, by three separate claims:

- **Complete** — no request that Claude Code sent is missing from the log.
- **Exact** — what we stored is byte-for-byte what was sent and received.
- **Sufficient** — replaying a logged request, using nothing but the log,
  makes the model behave the way it did in the original run.

"The final answer looks similar" alone is weak evidence (model output varies
from run to run), so most checks below are deterministic.

## Checks

| Id | Claim | Check | Needs API key |
|---|---|---|---|
| P1 | Complete | Every host and path in the recording is classified; no unknowns; no TLS handshake failures (a client that rejected our CA is traffic we did not see); flows without a response only in class `telemetry` (F-014) | no |
| P2 | Complete | The set of assistant `message.id`s in the CLI `stream-json` output equals the set of message ids in the logged inference responses, in both directions; the usage in the CLI `result` event equals the final usage summed over those responses, field by field. Per-message usage in the CLI equals `message_start` usage, not final usage (F-010) — informational | no |
| T1 | Exact | Request bodies and SSE streams are in the mitmproxy dump as raw bytes, as received (the stream may be gzip, F-008); each stream decompresses without error and parses to `message_stop`; decompressed and parsed forms are derived and carry the sha256 of the raw bytes they came from; unknown event/block/delta types are errors. Whether the bytes are the right ones is shown by P2 and T3, which compare against the CLI's own view | no |
| T2 | Exact | Chain consistency: request N+1 = messages of request N + assistant message assembled from response N + new user/tool_result content, after normalization. Every other difference is printed as a diff | no |
| T3 | Exact | Final text assembled from the last SSE response equals `result` in the CLI output | no |
| D1 | Sufficient | The API accepts the replayed request: HTTP 200, the stream runs to `message_stop`, no `error` event, and no `anthropic-thinking-prefix-mismatch` response header (the API accepts a request whose text before an echoed thinking block was changed, and marks it with that header, F-053) | yes |
| D2 | Sufficient | Total input tokens (`input_tokens + cache_creation_input_tokens + cache_read_input_tokens`) of the replay equal those of the original response | yes |
| D3 | Sufficient | One row per record. The recorded decision — `stop_reason`, the set of block types apart from `thinking`, and for a tool call the tool name and input — is reproduced by more than half of the complete unmutated replays of that record. Every deviating attempt is listed in the reason. The model's choice is not deterministic (F-050), so a single deviating attempt is reported, not failed | yes |
| D4 | Sufficient | One row per record, over the replays that have a text answer (at least two; a replay without text is counted and left out). Coarse by design, since three replays cannot support a sharp test: (a) the median word-set similarity (Jaccard, lower-cased words) between the original and the replays is at least half the lowest similarity between two replays; (b) the original's length lies between half the shortest and twice the longest replay. The reason also states whether the tight form of (a) — median not below the lowest replay pair — holds; that form fails about one record in five by chance alone | yes |
| K  | Control | Deliberately damaged logs must be noticed. Offline: each mutation makes a P or T check fail. Online: a replay of a damaged request is either rejected by the API or returns a different input-token total; "accepted with the same total" fails K | partly |

T2 compares parsed JSON, not bytes. Every difference between what request
N+1 should contain and what it does contain is either covered by a named rule
of the allow-list below or makes T2 fail. A rule is added here only after the
difference has been observed and written to `docs/FINDINGS.md`.

There is no rule for a moved `cache_control` marker: five steps showed none
(F-035); the marker's block turns into a string instead, which is R2. A rule
will be added when a category shows the need.

Rules R0 and R3–R5 are checks rather than exemptions: the value may change, but only
to the one value the rest of the log predicts. They tie each request to the
responses before it, which also supports completeness.

| Rule | Allowed difference | Finding |
|---|---|---|
| R0 | Chain start, checked on the first record of every chain (row `T2.0`, also on a run with a single record): no `cc_prev_req` in the billing line, `diagnostics.previous_message_id` null, and, if the chain carries `data_flow`, `data_flow.previous_message_ids` empty | F-028, F-042 |
| R2 | `messages[i].content` is an array of exactly one `text` block in request N and a string in request N+1 (or the reverse); the string equals the block's `text`; the block has no key besides `type`, `text`, `cache_control` | F-027, F-035 |
| R3 | `system[0].text` (billing-header line of `name=value;` fields): compared field by field. `cc_prompt_id` must equal the request's own `x-claude-code-prompt-id` header; `cc_prev_req` must be absent on the first record of a chain and otherwise equal the `request-id` response header of the previous record; `cc_turn_index` must not decrease; `cch` may differ but must keep its form (5 hex characters). Every other field, and the set of field names apart from `cc_prev_req`, must be equal | F-028 |
| R4 | `diagnostics.previous_message_id` must be null on the first record of a chain and otherwise equal the message id of the previous record's response | F-028 |
| R5 | Applies to a chain whose requests carry `data_flow` (subscription login; absent with the API key, F-042): `data_flow.previous_message_ids` must be exactly a list of one entry, the message id of the previous record's response. `data_flow` must be present in every request of a chain or in none; a chain where only some requests have it fails T2. For a chain without it the row says "R5 not applicable" | F-028, F-037, F-042 |

## Terms

- **Category** — a kind of interaction: A, B, ... I.
- **Case** — one prompt inside a category: A1, A2, ...
- **Scenario** — several cases run as one session, named by its ends, for
  example `A1-A5`. The first case is a fresh `claude -p`; each following case
  uses `--resume <session_id>`.
- **Run** — one recording of a case or a scenario: one directory under `logs/`.
- **Step** — one `claude -p` invocation inside a run; a scenario of five cases
  is a run of five steps.

Cases and scenarios are defined in `cases/<category>.toml`, one file per
category. Those files are part of the plan.

## Scope now: category A only (plain dialogue, no tools)

| Case | Prompt | Looks at |
|---|---|---|
| A1 | Say hello. | shortest possible exchange |
| A2 | Explain the Sieve of Eratosthenes. | long answer |
| A3 | Explain the Sieve of Eratosthenes in three sentences. | format constraint |
| A4 | Translate the previous answer into Russian. | uses the previous turn |
| A5 | Now explain it in more detail. | continues the dialogue |

The authoritative text is `cases/A.toml`; this table is a copy for reading.

Stages:

1. **Case A1** — capture, parsing, P1, P2, T1, T3. **Done** (tasks 001–004):
   a `clean` A1 run passes all four checks.
2. **Scenario A1-A2** — first `--resume` boundary. **Done** (tasks 005, 006):
   all checks pass on two runs; T2 under rules R2–R5.
3. **Scenario A1-A5** — whole chain. **Done** (task 006): 16 rows, all PASS.
   The offline part of category A is complete under the subscription login.
4. **With the API key. Done** (tasks 007, 008), on one key recording of
   `A1-A5` replayed 26–29 minutes later:
   - D1: 15 of 15 replays accepted. D2: 15 of 15 totals equal; the first
     replay of records 1–4 reproduces even the original's cache split.
   - K: both damaged requests were accepted but counted differently, and one
     was marked by the API with a prefix-mismatch header.
   - D3: 14 of 15 attempts decide as recorded; one replay of record 5 chose a
     tool call instead of text. D4: lengths in range for all five records;
     the tight similarity threshold missed by 0.02 on two records.
   - Task 009 recomputes D1, D3 and D4 under the wording above, offline.

**Category A is complete.** What it shows: the log is complete (P1, P2),
exact (T1–T3) and sufficient to make the API accept, count and answer a
replayed request the way it did the original (D1, D2, K). What it does not
show: that the model repeats itself. Its answer, and once even its choice
between text and a tool call, varies between identical requests.

Categories B–I (search, OS tools, project work, agents, errors, permissions, MCP,
subagents) come later and are out of scope until this file says otherwise.

## Components

| Tool | Purpose |
|---|---|
| `tools/viamitm` | run one command with proxy env vars set, without touching the shell env |
| `tools/run_case` | start capture, run a case or a scenario, save CLI output and a manifest |
| `tools/inventory` | sanitized overview of a recorded run (P1) |
| `tools/extract` | recording → one record per `/v1/messages` call, grouped into chains |
| `tools/verify` | P1, P2, T1, T2, T3 and the K mutations |
| `tools/replay` | D1–D4 |

## Recording rules

- Capture is plain `mitmdump -w` with two built-in options and no addon:
  `stream_large_bodies=1` (pass bodies through as they arrive — Claude Code
  reads SSE event by event and aborts a stream that stays silent too long) and
  `store_streamed_bodies=true` (keep the streamed bodies in the dump). The dump
  `flows.mitm` is the single source of truth for a run.
- Each recorded session runs in an empty scratch directory **outside this
  repository** (Claude Code loads `CLAUDE.md` from ancestor directories, F-012)
  and with a minimal environment.
- Two recording profiles. **`clean`** (default, used for all evidence) is
  Claude Code's own `--safe-mode` and nothing else (F-021): no user `CLAUDE.md`,
  auto memory, user plugins, account skills or MCP servers reach the session;
  the built-in tool list is unchanged. **`as-is`**: the machine's
  configuration untouched; for comparison only.
- Credential files are never copied, moved or edited to achieve isolation.
- Both `HTTPS_PROXY` and `HTTP_PROXY` are set; TLS handshake failures are
  taken from the mitmdump log.
- Each run has a manifest: tool versions, flags, timestamps, exit codes, and the
  kind of authentication used (`api_key` or `oauth` — the kind only).
- Recordings made under a subscription login are for tool debugging only.
  Evidence for D1–D4 uses recordings made with an API key, replayed with the
  same key.

## Replay rules

- Only a recording made with the API key is replayed; the tool refuses any
  other. The key is read from the owner's key file and never written anywhere.
- Send the raw recorded body, byte-for-byte, to the same path and query string.
- Send only these recorded headers: `anthropic-version`, `anthropic-beta`,
  `content-type`. Use our own `user-agent`. No `x-claude-code-*`, `x-app` or
  other header that would present the tool as Claude Code.
- If the API rejects such a request, that is a finding: record the status and
  the error type and message, and stop. Do not try other header sets.
- No automatic retries. One request per replay.
- Sending and checking are separate: every response is stored raw, and the D
  rows can be recomputed from the stored responses without the network.
- Replay never executes tools; it only compares what the model asks for.
- A replay is sent from a recording that passes `verify`. The age of the
  recording at the time of each replay is stored and reported; whether age
  matters (cache, thinking signatures) is a finding, not an assumption.
- A 429 or 529 answer says nothing about D1: the request may be sent once more
  after a minute, counted against the budget.
- K mutations are applied to the last record of the main chain only.
  `drop-last-exchange` removes the last `assistant` message and the `user`
  message immediately before it, and refuses if those two are not adjacent.
  `halve-system-message` halves the text of the first `system`-role message in
  `messages`.
